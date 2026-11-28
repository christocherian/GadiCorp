/* ho_json.h - fixed-size, allocation-free JSON tokenizer for one NDJSON command line. */
#ifndef HO_JSON_H
#define HO_JSON_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#define HJ_TOKENS 192
typedef struct { int begin, end, next; char type; } hj_token;
typedef struct { const char *s; int pos, count; hj_token t[HJ_TOKENS]; } hj_doc;
bool hj_parse(hj_doc *d, const char *s);
int hj_get(const hj_doc *d, int object, const char *key);      /* -1 missing; duplicates: last wins */
bool hj_has(const hj_doc *d, int object, const char *key);     /* key present (any value) */
bool hj_text(const hj_doc *d, int token, char *out, size_t n); /* printable ASCII string, no escapes */
bool hj_is(const hj_doc *d, int token, const char *s);
bool hj_u32(const hj_doc *d, int token, uint32_t *out);
bool hj_bool(const hj_doc *d, int token, bool *out);
bool hj_null(const hj_doc *d, int token);                      /* token is JSON null */
bool hj_is_true(const hj_doc *d, int token);
bool hj_int(const hj_doc *d, int token, int64_t *out);         /* an integer literal (no . / e) */
bool hj_num(const hj_doc *d, int token, double *out);          /* any finite number */
bool hj_is_object(const hj_doc *d, int token);
bool hj_raw(const hj_doc *d, int token, char *out, size_t n);  /* the token's JSON text */
#endif
