// SPDX-License-Identifier: GPL-2.0-only
/*
 * Copyright (c) 2016-2021, The Linux Foundation. All rights reserved.
 */

#define pr_fmt(fmt) "%s: " fmt, __func__

#include <linux/slab.h>
#include <linux/bitops.h>
#include <linux/delay.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/iopoll.h>
#include <linux/types.h>
#include <linux/of_platform.h>
#include <linux/extcon-provider.h>
#include <linux/soc/qcom/msm_ext_display.h>

struct msm_ext_disp_list {
	struct msm_ext_disp_init_data *data;
	struct list_head list;
};

struct msm_ext_disp {
	struct msm_ext_disp_data ext_disp_data;
	struct platform_device *pdev;
	struct msm_ext_disp_codec_id current_codec;
	struct msm_ext_disp_audio_codec_ops *ops;
	struct extcon_dev *audio_sdev[MSM_EXT_DISP_MAX_CODECS];
	bool audio_session_on;
	struct list_head display_list;
	struct mutex lock;
	bool update_audio;
};

static const unsigned int msm_ext_disp_supported_cable[] = {
	EXTCON_DISP_DP,
	EXTCON_DISP_HDMI,
	EXTCON_NONE,
};

static int msm_ext_disp_extcon_register(struct msm_ext_disp *ext_disp, int id)
{
	int ret;

	if (!ext_disp || !ext_disp->pdev || id < 0 || id >= MSM_EXT_DISP_MAX_CODECS)
		return -EINVAL;

	ext_disp->audio_sdev[id] = devm_extcon_dev_allocate(
			&ext_disp->pdev->dev, msm_ext_disp_supported_cable);
	if (IS_ERR(ext_disp->audio_sdev[id]))
		return PTR_ERR(ext_disp->audio_sdev[id]);

	ret = devm_extcon_dev_register(&ext_disp->pdev->dev, ext_disp->audio_sdev[id]);
	if (ret)
		pr_err("audio registration failed: %d\n", ret);
	return ret;
}

static const char *msm_ext_disp_name(enum msm_ext_disp_type type)
{
	switch (type) {
	case EXT_DISPLAY_TYPE_HDMI:
		return "EXT_DISPLAY_TYPE_HDMI";
	case EXT_DISPLAY_TYPE_DP:
		return "EXT_DISPLAY_TYPE_DP";
	default:
		return "???";
	}
}

static bool msm_ext_disp_codec_valid(const struct msm_ext_disp_codec_id *codec)
{
	return codec &&
		(codec->type == EXT_DISPLAY_TYPE_HDMI || codec->type == EXT_DISPLAY_TYPE_DP) &&
		codec->ctrl_id == 0 && codec->stream_id >= 0 &&
		codec->stream_id < MSM_EXT_DISP_MAX_CODECS;
}

static int msm_ext_disp_add_intf_data(struct msm_ext_disp *ext_disp,
		struct msm_ext_disp_init_data *data)
{
	struct msm_ext_disp_list *node;

	if (!ext_disp || !data)
		return -EINVAL;
	node = kzalloc(sizeof(*node), GFP_KERNEL);
	if (!node)
		return -ENOMEM;
	node->data = data;
	list_add(&node->list, &ext_disp->display_list);
	pr_debug("Added new display (%s) ctrl (%d) stream (%d)\n",
		msm_ext_disp_name(data->codec.type), data->codec.ctrl_id, data->codec.stream_id);
	return 0;
}

static int msm_ext_disp_remove_intf_data(struct msm_ext_disp *ext_disp,
		struct msm_ext_disp_init_data *data)
{
	struct msm_ext_disp_list *node;

	if (!ext_disp || !data)
		return -EINVAL;
	list_for_each_entry(node, &ext_disp->display_list, list) {
		if (node->data == data) {
			list_del(&node->list);
			kfree(node);
			return 0;
		}
	}
	return -ENOENT;
}

static int msm_ext_disp_get_intf_data(struct msm_ext_disp *ext_disp,
		struct msm_ext_disp_codec_id *codec,
		struct msm_ext_disp_init_data **data)
{
	struct msm_ext_disp_list *node;

	if (!ext_disp || !data || !codec)
		return -EINVAL;
	*data = NULL;
	list_for_each_entry(node, &ext_disp->display_list, list) {
		if (node->data->codec.type == codec->type &&
		    node->data->codec.stream_id == codec->stream_id &&
		    node->data->codec.ctrl_id == codec->ctrl_id) {
			*data = node->data;
			return 0;
		}
	}
	return -ENODEV;
}

static int msm_ext_disp_process_audio(struct msm_ext_disp *ext_disp,
		struct msm_ext_disp_codec_id *codec,
		enum msm_ext_disp_cable_state new_state)
{
	struct extcon_dev *audio_sdev;
	int state, ret;

	if (!msm_ext_disp_codec_valid(codec))
		return -EINVAL;
	if (!ext_disp->ops)
		return -EPERM;
	audio_sdev = ext_disp->audio_sdev[codec->stream_id];
	state = extcon_get_state(audio_sdev, codec->type);
	if (state < 0)
		return state;
	if (state == !!new_state)
		return -EEXIST;
	ret = extcon_set_state_sync(audio_sdev, codec->type, !!new_state);
	if (ret)
		pr_err("Failed to set state. Error = %d\n", ret);
	return ret;
}

static struct msm_ext_disp *msm_ext_disp_validate_and_get(
		struct platform_device *pdev,
		struct msm_ext_disp_codec_id *codec,
		enum msm_ext_disp_cable_state state)
{
	struct msm_ext_disp_data *data;

	if (!pdev || !msm_ext_disp_codec_valid(codec) ||
	    state < EXT_DISPLAY_CABLE_DISCONNECT || state >= EXT_DISPLAY_CABLE_STATE_MAX)
		return ERR_PTR(-EINVAL);
	data = platform_get_drvdata(pdev);
	if (!data)
		return ERR_PTR(-ENODEV);
	return container_of(data, struct msm_ext_disp, ext_disp_data);
}

static int msm_ext_disp_update_audio_ops(struct msm_ext_disp *ext_disp,
		struct msm_ext_disp_codec_id *codec)
{
	struct msm_ext_disp_init_data *data = NULL;
	int ret;

	ret = msm_ext_disp_get_intf_data(ext_disp, codec, &data);
	if (ret)
		return ret;
	if (!ext_disp->ops)
		return -ENODEV;
	*ext_disp->ops = data->codec_ops;
	ext_disp->current_codec = *codec;
	ext_disp->ext_disp_data.intf_pdev = data->pdev;
	ext_disp->ext_disp_data.intf_data = data->intf_data;
	return 0;
}

static int msm_ext_disp_audio_config(struct platform_device *pdev,
		struct msm_ext_disp_codec_id *codec,
		enum msm_ext_disp_cable_state state)
{
	struct msm_ext_disp *ext_disp;

	ext_disp = msm_ext_disp_validate_and_get(pdev, codec, state);
	if (IS_ERR(ext_disp))
		return PTR_ERR(ext_disp);
	if (state == EXT_DISPLAY_CABLE_CONNECT)
		return msm_ext_disp_select_audio_codec(pdev, codec);
	mutex_lock(&ext_disp->lock);
	if (ext_disp->ops)
		memset(ext_disp->ops, 0, sizeof(*ext_disp->ops));
	ext_disp->current_codec.type = EXT_DISPLAY_TYPE_MAX;
	ext_disp->ext_disp_data.intf_pdev = NULL;
	ext_disp->ext_disp_data.intf_data = NULL;
	mutex_unlock(&ext_disp->lock);
	return 0;
}

static int msm_ext_disp_audio_notify(struct platform_device *pdev,
		struct msm_ext_disp_codec_id *codec,
		enum msm_ext_disp_cable_state state)
{
	struct msm_ext_disp *ext_disp;
	int ret;

	ext_disp = msm_ext_disp_validate_and_get(pdev, codec, state);
	if (IS_ERR(ext_disp))
		return PTR_ERR(ext_disp);
	mutex_lock(&ext_disp->lock);
	ret = msm_ext_disp_process_audio(ext_disp, codec, state);
	mutex_unlock(&ext_disp->lock);
	return ret;
}

/* Only notify a real registered interface; this does not manufacture ready. */
static int msm_ext_disp_ready_for_display(struct msm_ext_disp *ext_disp)
{
	struct msm_ext_disp_init_data *data = NULL;
	int (*ready)(struct platform_device *);
	int ret;

	mutex_lock(&ext_disp->lock);
	ret = msm_ext_disp_get_intf_data(ext_disp, &ext_disp->current_codec, &data);
	if (ret || !ext_disp->ops) {
		mutex_unlock(&ext_disp->lock);
		return ret ? ret : -ENODEV;
	}
	*ext_disp->ops = data->codec_ops;
	ready = data->codec_ops.ready;
	mutex_unlock(&ext_disp->lock);
	return ready ? ready(ext_disp->pdev) : -ENODEV;
}

int msm_hdmi_register_audio_codec(struct platform_device *pdev,
		struct msm_ext_disp_audio_codec_ops *ops)
{
	return msm_ext_disp_register_audio_codec(pdev, ops);
}

int msm_ext_disp_register_audio_codec(struct platform_device *pdev,
		struct msm_ext_disp_audio_codec_ops *ops)
{
	struct msm_ext_disp_data *data;
	struct msm_ext_disp *ext_disp;
	bool notify_ready = false;
	int ret = 0;

	if (!pdev || !ops)
		return -EINVAL;
	data = platform_get_drvdata(pdev);
	if (!data)
		return -ENODEV;
	ext_disp = container_of(data, struct msm_ext_disp, ext_disp_data);
	mutex_lock(&ext_disp->lock);
	if (ext_disp->ops) {
		ret = -EALREADY;
		goto unlock;
	}
	ext_disp->ops = ops;
	if (ext_disp->update_audio) {
		ret = msm_ext_disp_update_audio_ops(ext_disp, &ext_disp->current_codec);
		if (!ret) {
			ret = msm_ext_disp_process_audio(ext_disp, &ext_disp->current_codec,
							EXT_DISPLAY_CABLE_CONNECT);
			if (ret == -EEXIST)
				ret = 0;
		}
		if (!ret)
			ext_disp->update_audio = false;
	}
	if (ret) {
		memset(ops, 0, sizeof(*ops));
		ext_disp->ops = NULL;
	} else {
		notify_ready = ext_disp->current_codec.type != EXT_DISPLAY_TYPE_MAX;
	}
unlock:
	mutex_unlock(&ext_disp->lock);
	if (!ret && notify_ready)
		ret = msm_ext_disp_ready_for_display(ext_disp);
	if (ret) {
		mutex_lock(&ext_disp->lock);
		if (ext_disp->ops == ops) {
			memset(ops, 0, sizeof(*ops));
			ext_disp->ops = NULL;
		}
		mutex_unlock(&ext_disp->lock);
	}
	return ret;
}
EXPORT_SYMBOL(msm_ext_disp_register_audio_codec);

int msm_ext_disp_unregister_audio_codec(struct platform_device *pdev,
		struct msm_ext_disp_audio_codec_ops *ops)
{
	struct msm_ext_disp_data *data;
	struct msm_ext_disp *ext_disp;
	int ret = 0;

	if (!pdev || !ops)
		return -EINVAL;
	data = platform_get_drvdata(pdev);
	if (!data)
		return -ENODEV;
	ext_disp = container_of(data, struct msm_ext_disp, ext_disp_data);
	mutex_lock(&ext_disp->lock);
	if (ext_disp->ops != ops) {
		ret = -ENOENT;
	} else {
		memset(ops, 0, sizeof(*ops));
		ext_disp->ops = NULL;
	}
	mutex_unlock(&ext_disp->lock);
	return ret;
}
EXPORT_SYMBOL(msm_ext_disp_unregister_audio_codec);

int msm_ext_disp_select_audio_codec(struct platform_device *pdev,
		struct msm_ext_disp_codec_id *codec)
{
	struct msm_ext_disp_data *data;
	struct msm_ext_disp *ext_disp;
	int ret;

	if (!pdev || !msm_ext_disp_codec_valid(codec))
		return -EINVAL;
	data = platform_get_drvdata(pdev);
	if (!data)
		return -ENODEV;
	ext_disp = container_of(data, struct msm_ext_disp, ext_disp_data);
	mutex_lock(&ext_disp->lock);
	if (!ext_disp->ops) {
		ext_disp->update_audio = true;
		ext_disp->current_codec = *codec;
		ret = -ENODEV;
	} else {
		ret = msm_ext_disp_update_audio_ops(ext_disp, codec);
	}
	mutex_unlock(&ext_disp->lock);
	return ret;
}
EXPORT_SYMBOL(msm_ext_disp_select_audio_codec);

static int msm_ext_disp_validate_intf(struct msm_ext_disp_init_data *data)
{
	struct msm_ext_disp_audio_codec_ops *ops;

	if (!data || !data->pdev || !msm_ext_disp_codec_valid(&data->codec))
		return -EINVAL;
	ops = &data->codec_ops;
	if (!ops->audio_info_setup || !ops->get_audio_edid_blk || !ops->cable_status ||
	    !ops->get_intf_id || !ops->teardown_done || !ops->acknowledge || !ops->ready)
		return -EINVAL;
	return 0;
}

int msm_ext_disp_register_intf(struct platform_device *pdev,
		struct msm_ext_disp_init_data *init_data)
{
	struct msm_ext_disp_init_data *existing = NULL;
	struct msm_ext_disp_data *data;
	struct msm_ext_disp *ext_disp;
	int ret;

	if (!pdev || !init_data)
		return -EINVAL;
	data = platform_get_drvdata(pdev);
	if (!data)
		return -ENODEV;
	ext_disp = container_of(data, struct msm_ext_disp, ext_disp_data);
	mutex_lock(&ext_disp->lock);
	ret = msm_ext_disp_validate_intf(init_data);
	if (ret)
		goto unlock;
	ret = msm_ext_disp_get_intf_data(ext_disp, &init_data->codec, &existing);
	if (!ret) {
		ret = -EEXIST;
		goto unlock;
	}
	ret = msm_ext_disp_add_intf_data(ext_disp, init_data);
	if (ret)
		goto unlock;
	init_data->intf_ops.audio_config = msm_ext_disp_audio_config;
	init_data->intf_ops.audio_notify = msm_ext_disp_audio_notify;
unlock:
	mutex_unlock(&ext_disp->lock);
	return ret;
}
EXPORT_SYMBOL(msm_ext_disp_register_intf);

int msm_ext_disp_deregister_intf(struct platform_device *pdev,
		struct msm_ext_disp_init_data *init_data)
{
	struct msm_ext_disp_data *data;
	struct msm_ext_disp *ext_disp;
	int ret;

	if (!pdev || !init_data)
		return -EINVAL;
	data = platform_get_drvdata(pdev);
	if (!data)
		return -ENODEV;
	ext_disp = container_of(data, struct msm_ext_disp, ext_disp_data);
	mutex_lock(&ext_disp->lock);
	ret = msm_ext_disp_remove_intf_data(ext_disp, init_data);
	if (!ret) {
		init_data->intf_ops.audio_config = NULL;
		init_data->intf_ops.audio_notify = NULL;
		if (ext_disp->ext_disp_data.intf_data == init_data->intf_data) {
			if (ext_disp->ops)
				memset(ext_disp->ops, 0, sizeof(*ext_disp->ops));
			ext_disp->ext_disp_data.intf_pdev = NULL;
			ext_disp->ext_disp_data.intf_data = NULL;
			ext_disp->current_codec.type = EXT_DISPLAY_TYPE_MAX;
		}
	}
	mutex_unlock(&ext_disp->lock);
	return ret;
}
EXPORT_SYMBOL(msm_ext_disp_deregister_intf);

static int msm_ext_disp_probe(struct platform_device *pdev)
{
	struct msm_ext_disp *ext_disp;
	int ret, id;

	if (!pdev->dev.of_node)
		return -ENODEV;
	ext_disp = devm_kzalloc(&pdev->dev, sizeof(*ext_disp), GFP_KERNEL);
	if (!ext_disp)
		return -ENOMEM;
	ext_disp->pdev = pdev;
	mutex_init(&ext_disp->lock);
	INIT_LIST_HEAD(&ext_disp->display_list);
	ext_disp->current_codec.type = EXT_DISPLAY_TYPE_MAX;
	platform_set_drvdata(pdev, &ext_disp->ext_disp_data);
	for (id = 0; id < MSM_EXT_DISP_MAX_CODECS; id++) {
		ret = msm_ext_disp_extcon_register(ext_disp, id);
		if (ret)
			goto failed;
	}
	/* Children may register audio codec ops immediately; state is ready first. */
	ret = of_platform_populate(pdev->dev.of_node, NULL, NULL, &pdev->dev);
	if (!ret)
		return 0;
	of_platform_depopulate(&pdev->dev);
failed:
	platform_set_drvdata(pdev, NULL);
	mutex_destroy(&ext_disp->lock);
	/* devres releases only successfully registered extcon resources. */
	return ret;
}

static int msm_ext_disp_remove(struct platform_device *pdev)
{
	struct msm_ext_disp_data *data = platform_get_drvdata(pdev);
	struct msm_ext_disp *ext_disp = container_of(data, struct msm_ext_disp, ext_disp_data);
	struct msm_ext_disp_list *node, *next;

	of_platform_depopulate(&pdev->dev);
	mutex_lock(&ext_disp->lock);
	list_for_each_entry_safe(node, next, &ext_disp->display_list, list) {
		node->data->intf_ops.audio_config = NULL;
		node->data->intf_ops.audio_notify = NULL;
		list_del(&node->list);
		kfree(node);
	}
	ext_disp->ops = NULL;
	mutex_unlock(&ext_disp->lock);
	mutex_destroy(&ext_disp->lock);
	platform_set_drvdata(pdev, NULL);
	return 0;
}

static const struct of_device_id msm_ext_dt_match[] = {
	{ .compatible = "qcom,msm-ext-disp" },
	{ }
};
MODULE_DEVICE_TABLE(of, msm_ext_dt_match);

static struct platform_driver msm_ext_disp_driver = {
	.probe = msm_ext_disp_probe,
	.remove = msm_ext_disp_remove,
	.driver = {
		.name = "msm-ext-disp",
		.of_match_table = msm_ext_dt_match,
		.suppress_bind_attrs = true,
	},
};
module_platform_driver(msm_ext_disp_driver);

MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("MSM External Display");
