/* Test-only wrapper around the unchanged lprip parser. No collector is run. */
#include "protocol.h"
#include <stdlib.h>
typedef struct { lp_parser p; unsigned cuts,records; } sample;
static int rec(void *v,unsigned char ctl,const unsigned char *b,size_t n,uint64_t off) {
    (void)ctl;(void)b;(void)n;(void)off;((sample *)v)->records++;return 0;
}
static int end(void *v,uint64_t off) { (void)off;((sample *)v)->cuts++;return 0; }
void *p_new(int plain) {
    sample *s=calloc(1,sizeof *s);if (!s)return NULL;
    lp_parser_init(&s->p,1048576,0,rec,end,s);s->p.plain_native=plain;return s;
}
void p_free(void *v) { sample *s=v;lp_parser_destroy(&s->p);free(s); }
int p_feed(void *v,const unsigned char *b,size_t n) { return lp_parser_feed(&((sample *)v)->p,b,n); }
unsigned p_cuts(void *v) { return ((sample *)v)->cuts; }
unsigned p_records(void *v) { return ((sample *)v)->records; }
size_t p_pending(void *v) { return ((sample *)v)->p.length; }
