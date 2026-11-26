// SPDX-License-Identifier: Apache-2.0
// Independent offline witness for Android init's tokenizer. No command is executed.
// next_token is the AOSP android16-release implementation, with the
// android-base FALLTHROUGH_INTENDED macro replaced by [[fallthrough]].
// Copyright (C) 2008 The Android Open Source Project
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

enum { T_EOF, T_TEXT, T_NEWLINE };
struct parse_state {
    char* ptr;
    char* text;
    int line;
    int nexttoken;
};

int next_token(struct parse_state* state) {
    char* x = state->ptr;
    char* s;
    if (state->nexttoken) {
        int t = state->nexttoken;
        state->nexttoken = 0;
        return t;
    }
    for (;;) {
        switch (*x) {
        case 0: state->ptr = x; return T_EOF;
        case '\n': x++; state->ptr = x; return T_NEWLINE;
        case ' ': case '\t': case '\r': x++; continue;
        case '#':
            while (*x && (*x != '\n')) x++;
            if (*x == '\n') { state->ptr = x + 1; return T_NEWLINE; }
            state->ptr = x;
            return T_EOF;
        default: goto text;
        }
    }
textdone:
    state->ptr = x;
    *s = 0;
    return T_TEXT;
text:
    state->text = s = x;
textresume:
    for (;;) {
        switch (*x) {
        case 0: goto textdone;
        case ' ': case '\t': case '\r': x++; goto textdone;
        case '\n': state->nexttoken = T_NEWLINE; x++; goto textdone;
        case '"':
            x++;
            for (;;) {
                switch (*x) {
                case 0: state->ptr = x; return T_EOF;
                case '"': x++; goto textresume;
                default: *s++ = *x++;
                }
            }
        case '\\':
            x++;
            switch (*x) {
            case 0: goto textdone;
            case 'n': *s++ = '\n'; x++; break;
            case 'r': *s++ = '\r'; x++; break;
            case 't': *s++ = '\t'; x++; break;
            case '\\': *s++ = '\\'; x++; break;
            case '\r':
                if (x[1] != '\n') { x++; continue; }
                x++;
                [[fallthrough]];
            case '\n':
                state->line++;
                x++;
                while ((*x == ' ') || (*x == '\t')) x++;
                continue;
            default: *s++ = *x++;
            }
            continue;
        default: *s++ = *x++;
        }
    }
}

static void escaped(const std::string& text) {
    for (unsigned char c : text) {
        if (c == '\n') std::cout << "\\n";
        else if (c == '\t') std::cout << "\\t";
        else if (c == '\\') std::cout << "\\\\";
        else std::cout << c;
    }
}

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    std::ifstream in(argv[1], std::ios::binary);
    if (!in) return 2;
    std::string data{std::istreambuf_iterator<char>(in), {}};
    data.push_back('\n');
    data.push_back('\0');
    parse_state state{data.data(), nullptr, 0, 0};
    std::vector<std::string> args;
    size_t actions = 0, imports = 0;
    for (;;) {
        int token = next_token(&state);
        if (token == T_EOF) {
            std::cout << "EOF pending_arguments=" << args.size()
                      << " actions=" << actions << " imports=" << imports << '\n';
            if (!args.empty()) {
                std::cout << "pending_first=";
                escaped(args.front());
                std::cout << '\n';
            }
            return 0;
        }
        if (token == T_TEXT) {
            args.emplace_back(state.text);
            continue;
        }
        ++state.line;
        if (args.empty()) continue;
        if (args.front() == "on") ++actions;
        if (args.front() == "import") ++imports;
        std::cout << "line=" << state.line << " argc=" << args.size() << '\n';
        for (size_t i = 0; i < args.size(); ++i) {
            std::cout << "  [" << i << "] ";
            escaped(args[i]);
            std::cout << '\n';
        }
        args.clear();
    }
}
