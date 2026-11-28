#include "ho_json.h"
#include <string.h>

static bool is_digit(char c) { return c >= '0' && c <= '9'; }
static bool is_hex(char c) { return is_digit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'); }
static void ws(hj_doc *d) {
    while (d->s[d->pos] == ' ' || d->s[d->pos] == '\t' || d->s[d->pos] == '\r' || d->s[d->pos] == '\n') ++d->pos;
}
static bool delim(char c) { return c == 0 || c == ' ' || c == '\t' || c == '\r' || c == '\n' || c == ',' || c == '}' || c == ']'; }

static int value(hj_doc *d, unsigned depth) {
    int i, j;
    char c;
    if (depth > 12 || d->count == HJ_TOKENS) return -1;
    ws(d);
    i = d->count++;
    c = d->s[d->pos];
    d->t[i].begin = d->pos;
    d->t[i].type = c;
    if (c == '{' || c == '[') {
        char close = c == '{' ? '}' : ']';
        ++d->pos;
        ws(d);
        if (d->s[d->pos] != close) {
            for (;;) {
                if (c == '{') {
                    if (d->s[d->pos] != '"' || value(d, depth + 1) < 0) return -1;
                    ws(d);
                    if (d->s[d->pos++] != ':') return -1;
                }
                if (value(d, depth + 1) < 0) return -1;
                ws(d);
                if (d->s[d->pos] == close) break;
                if (d->s[d->pos++] != ',') return -1;
                ws(d);
            }
        }
        ++d->pos;
    } else if (c == '"') {
        ++d->pos;
        while (d->s[d->pos] && d->s[d->pos] != '"') {
            unsigned char b = (unsigned char)d->s[d->pos++];
            if (b < 32) return -1;
            if (b == '\\') {
                c = d->s[d->pos++];
                if (!c || !strchr("\"\\/bfnrtu", c)) return -1;
                if (c == 'u')
                    for (j = 0; j < 4; ++j)
                        if (!is_hex(d->s[d->pos++])) return -1;
            }
        }
        if (d->s[d->pos++] != '"') return -1;
    } else {
        int start = d->pos, k;
        while (!delim(d->s[d->pos]) && d->s[d->pos] != ':' && d->s[d->pos] != '{' && d->s[d->pos] != '[') ++d->pos;
        j = d->pos - start;
        if (!j) return -1;
        if (!((j == 4 && (!memcmp(d->s + start, "true", 4) || !memcmp(d->s + start, "null", 4))) ||
              (j == 5 && !memcmp(d->s + start, "false", 5)))) {
            k = start;
            if (d->s[k] == '-') ++k;
            if (k == d->pos || !is_digit(d->s[k])) return -1;
            if (d->s[k] == '0') ++k;
            else while (k < d->pos && is_digit(d->s[k])) ++k;
            if (k < d->pos && d->s[k] == '.') {
                ++k;
                if (k == d->pos || !is_digit(d->s[k])) return -1;
                while (k < d->pos && is_digit(d->s[k])) ++k;
            }
            if (k < d->pos && (d->s[k] == 'e' || d->s[k] == 'E')) {
                ++k;
                if (k < d->pos && (d->s[k] == '+' || d->s[k] == '-')) ++k;
                if (k == d->pos || !is_digit(d->s[k])) return -1;
                while (k < d->pos && is_digit(d->s[k])) ++k;
            }
            if (k != d->pos) return -1;
            d->t[i].type = '0'; /* number */
        }
    }
    d->t[i].end = d->pos;
    d->t[i].next = d->count;
    return i;
}

bool hj_parse(hj_doc *d, const char *s) {
    d->s = s;
    d->pos = 0;
    d->count = 0;
    if (value(d, 0) != 0) return false;
    ws(d);
    return d->s[d->pos] == 0;
}
bool hj_is(const hj_doc *d, int i, const char *s) {
    size_t n = strlen(s);
    return i >= 0 && d->t[i].type == '"' && d->t[i].end - d->t[i].begin == (int)n + 2 &&
           !memcmp(d->s + d->t[i].begin + 1, s, n);
}
static int find(const hj_doc *d, int object, const char *key, int *dups) {
    int i, found = -1;
    *dups = 0;
    if (object < 0 || d->t[object].type != '{') return -1;
    for (i = object + 1; i < d->t[object].next;) {
        int v = i + 1;
        if (hj_is(d, i, key)) {
            if (found >= 0) ++*dups;
            found = v;
        }
        i = d->t[v].next;
    }
    return found;
}
int hj_get(const hj_doc *d, int object, const char *key) {
    int dups; /* a duplicated key: the last one wins, as in the reference (Python json) */
    return find(d, object, key, &dups);
}
bool hj_has(const hj_doc *d, int object, const char *key) {
    int dups;
    return find(d, object, key, &dups) >= 0;
}
bool hj_text(const hj_doc *d, int i, char *out, size_t n) {
    size_t j, len;
    if (i < 0 || d->t[i].type != '"') return false;
    len = (size_t)(d->t[i].end - d->t[i].begin - 2);
    if (len >= n) return false;
    /* Identifiers are deliberately restricted: no JSON escapes/control chars/non-ASCII. This makes
       output escaping unnecessary, without truncation. */
    for (j = 0; j < len; ++j) {
        unsigned char c = (unsigned char)d->s[d->t[i].begin + 1 + (int)j];
        if (c < 32 || c > 126 || c == '\\' || c == '"') return false;
        out[j] = (char)c;
    }
    out[len] = 0;
    return true;
}
bool hj_null(const hj_doc *d, int i) {
    return i >= 0 && d->t[i].end - d->t[i].begin == 4 && !memcmp(d->s + d->t[i].begin, "null", 4);
}
bool hj_is_true(const hj_doc *d, int i) {
    return i >= 0 && d->t[i].end - d->t[i].begin == 4 && !memcmp(d->s + d->t[i].begin, "true", 4);
}
bool hj_bool(const hj_doc *d, int i, bool *out) {
    if (i < 0) return false;
    if (hj_is_true(d, i)) { *out = true; return true; }
    if (d->t[i].end - d->t[i].begin == 5 && !memcmp(d->s + d->t[i].begin, "false", 5)) { *out = false; return true; }
    return false;
}
bool hj_is_object(const hj_doc *d, int i) { return i >= 0 && d->t[i].type == '{'; }
bool hj_int(const hj_doc *d, int i, int64_t *out) {
    int j, b, e;
    bool neg = false;
    uint64_t v = 0;
    if (i < 0 || d->t[i].type != '0') return false;
    b = d->t[i].begin;
    e = d->t[i].end;
    if (d->s[b] == '-') { neg = true; ++b; }
    for (j = b; j < e; ++j) {
        unsigned digit;
        if (!is_digit(d->s[j])) return false; /* '.', 'e' -> a float literal */
        digit = (unsigned)(d->s[j] - '0');
        if (v > (UINT64_C(9223372036854775807) - digit) / 10) return false;
        v = v * 10 + digit;
    }
    *out = neg ? -(int64_t)v : (int64_t)v;
    return true;
}
bool hj_u32(const hj_doc *d, int i, uint32_t *out) {
    int64_t v;
    if (!hj_int(d, i, &v) || v < 0 || v > (int64_t)UINT32_MAX) return false;
    *out = (uint32_t)v;
    return true;
}
bool hj_num(const hj_doc *d, int i, double *out) {
    int j, e;
    bool neg = false, eneg = false;
    double mant = 0.0, scale = 1.0;
    int frac = 0, ex = 0;
    if (i < 0 || d->t[i].type != '0') return false;
    j = d->t[i].begin;
    e = d->t[i].end;
    if (d->s[j] == '-') { neg = true; ++j; }
    while (j < e && is_digit(d->s[j])) mant = mant * 10.0 + (double)(d->s[j++] - '0');
    if (j < e && d->s[j] == '.') {
        ++j;
        while (j < e && is_digit(d->s[j])) { mant = mant * 10.0 + (double)(d->s[j++] - '0'); ++frac; }
    }
    if (j < e && (d->s[j] == 'e' || d->s[j] == 'E')) {
        ++j;
        if (d->s[j] == '+' || d->s[j] == '-') eneg = d->s[j++] == '-';
        while (j < e && is_digit(d->s[j])) {
            ex = ex * 10 + (d->s[j++] - '0');
            if (ex > 400) return false; /* not finite / not meaningful here */
        }
    }
    ex = (eneg ? -ex : ex) - frac;
    if (ex >= 0) {
        while (ex-- > 0) scale *= 10.0;
        mant *= scale;
    } else {
        while (ex++ < 0) scale *= 10.0;
        mant /= scale; /* exact power of ten for short decimals: correctly rounded */
    }
    if (mant != mant || mant > 1e300) return false;
    *out = neg ? -mant : mant;
    return true;
}
bool hj_raw(const hj_doc *d, int i, char *out, size_t n) {
    size_t len;
    if (i < 0) return false;
    len = (size_t)(d->t[i].end - d->t[i].begin);
    if (len >= n) return false;
    memcpy(out, d->s + d->t[i].begin, len);
    out[len] = 0;
    return true;
}
