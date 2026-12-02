/* GF01 portable framing core. No hardware IO or command dispatch. */
#include <stdint.h>
#include <stddef.h>
#define GF_MAX_PAYLOAD 32u
#define GF_HEAD 7u
#define GF_MAX_BODY (GF_HEAD + GF_MAX_PAYLOAD + 2u)
#define GF_FLAG 0x7eu
#define GF_ESC 0x7du

enum gf_event { GF_NONE, GF_FRAME, GF_BAD };
struct gf_parser {
    uint8_t body[GF_MAX_BODY];
    uint8_t used, active, escape, bad;
};
static uint16_t gf_crc(const uint8_t *p, size_t n) {
    uint16_t crc = 0xffffu;
    while (n--) {
        crc ^= (uint16_t)*p++ << 8;
        for (unsigned k = 0; k < 8; ++k)
            crc = (uint16_t)((crc << 1) ^ ((crc & 0x8000u) ? 0x1021u : 0u));
    }
    return crc;
}
void gf_reset(struct gf_parser *p) {
    p->used = p->active = p->escape = p->bad = 0;
}
/* A closing flag also starts the next frame. Caller must consume a valid
 * body before feeding another byte. A timeout invokes gf_reset(). */
enum gf_event gf_feed(struct gf_parser *p, uint8_t b) {
    if (b == GF_FLAG) {
        enum gf_event e = GF_NONE;
        if (p->active && (p->used || p->escape || p->bad)) {
            e = GF_BAD;
            if (!p->bad && !p->escape && p->used >= GF_HEAD + 2u &&
                p->body[0] == 1u && p->body[6] <= GF_MAX_PAYLOAD &&
                p->used == GF_HEAD + p->body[6] + 2u) {
                size_t n = p->used - 2u;
                uint16_t wire = (uint16_t)((uint16_t)p->body[n] << 8) | p->body[n+1];
                if (gf_crc(p->body, n) == wire) e = GF_FRAME;
            }
        }
        p->active = 1; p->used = p->escape = p->bad = 0;
        return e;
    }
    if (!p->active || p->bad) return GF_NONE;
    if (p->escape) {
        p->escape = 0;
        if (b != (GF_FLAG ^ 0x20u) && b != (GF_ESC ^ 0x20u)) {
            p->bad = 1; return GF_NONE;
        }
        b ^= 0x20u;
    } else if (b == GF_ESC) {
        p->escape = 1; return GF_NONE;
    }
    if (p->used >= GF_MAX_BODY) p->bad = 1;
    else p->body[p->used++] = b;
    return GF_NONE;
}
#ifdef GF01_TEST
#include <assert.h>
#include <stdio.h>
#include <string.h>
static size_t encode(uint8_t *out, const uint8_t *body, size_t n) {
    uint16_t c = gf_crc(body,n);
    size_t k=0; out[k++]=GF_FLAG;
    for(size_t i=0;i<n+2;i++) {
        uint8_t b=i<n?body[i]:(i==n?(uint8_t)(c>>8):(uint8_t)c);
        if(b==GF_FLAG||b==GF_ESC) {out[k++]=GF_ESC;b^=0x20u;}
        out[k++]=b;
    }
    out[k++]=GF_FLAG; return k;
}
static enum gf_event feed(struct gf_parser *p,const uint8_t *w,size_t n) {
    enum gf_event e=GF_NONE;
    for(size_t i=0;i<n;i++) {enum gf_event q=gf_feed(p,w[i]);if(q!=GF_NONE)e=q;}
    return e;
}
int main(void) {
    struct gf_parser p; uint8_t w[2*GF_MAX_BODY+2],body[GF_HEAD+GF_MAX_PAYLOAD];
    gf_reset(&p);
    assert(gf_crc((const uint8_t*)"123456789",9)==0x29b1u);
    for(uint32_t i=0;i<100000;i++) {
        body[0]=1;body[1]=0x10;
        for(unsigned j=0;j<4;j++)body[2+j]=(uint8_t)(i>>(8*j));
        body[6]=(uint8_t)(i%33);
        for(unsigned j=0;j<body[6];j++)body[7+j]=(uint8_t)(i+j);
        size_t n=GF_HEAD+body[6],k=encode(w,body,n);
        assert(feed(&p,w,k)==GF_FRAME);assert(!memcmp(p.body,body,n));
        w[1]^=1; assert(feed(&p,w,k)==GF_BAD);w[1]^=1;
        assert(feed(&p,w,k)==GF_FRAME);
    }
    size_t k=encode(w,body,GF_HEAD+body[6]);
    for(size_t j=2;j<k-1;j++) {
        gf_reset(&p);assert(feed(&p,w,j)==GF_NONE);
        assert(gf_feed(&p,GF_FLAG)==GF_BAD);
        assert(feed(&p,w,k)==GF_FRAME);
    }
    gf_reset(&p);gf_feed(&p,GF_FLAG);
    for(unsigned j=0;j<100;j++)gf_feed(&p,1);
    assert(gf_feed(&p,GF_FLAG)==GF_BAD);assert(feed(&p,w,k)==GF_FRAME);
    gf_reset(&p);gf_feed(&p,GF_FLAG);gf_feed(&p,GF_ESC);gf_feed(&p,1);
    assert(gf_feed(&p,GF_FLAG)==GF_BAD);assert(feed(&p,w,k)==GF_FRAME);
    gf_reset(&p);feed(&p,w,k-1);gf_reset(&p);assert(feed(&p,w,k)==GF_FRAME);
    puts("PASS: CRC vector, 100000 framing round trips and corruptions, truncation, overflow, escapes, timeout recovery");
    return 0;
}
#endif
