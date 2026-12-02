/* GF01 portable transaction contract. No controller or vehicle IO. */
#include <stdint.h>
#include <stddef.h>

enum gf_state { GF_PASSIVE, GF_READY, GF_PENDING, GF_FAULT };
enum gf_outcome { GF_COMPLETED, GF_AMBIGUOUS, GF_BUS_FAULT };
struct gf_token { uint32_t epoch, seq; };
struct gf_lifecycle {
    enum gf_state state;
    uint32_t epoch, expected;
    struct gf_token pending;
    uint8_t pending_started, exhausted;
    uint32_t accepted, started, completed, rejected, arbitration, faults;
};
static void increment(uint32_t *n) { if (*n != UINT32_MAX) ++*n; }
static int same(struct gf_token a, struct gf_token b) {
    return a.epoch == b.epoch && a.seq == b.seq;
}
void gf_fault(struct gf_lifecycle *s) {
    if (s->state != GF_FAULT) increment(&s->faults);
    s->state = GF_FAULT;
}
/* Start from zero-initialized storage. Epoch is RAM-local, not persistent
 * across MCU power cycles. A future handshake must supply fresh identity. */
int gf_session(struct gf_lifecycle *s, uint32_t epoch) {
    if (!epoch || epoch <= s->epoch || s->state == GF_PENDING) return -1;
    s->epoch = epoch; s->expected = 0; s->exhausted = 0;
    s->pending = (struct gf_token){0,0}; s->pending_started = 0; s->state = GF_PASSIVE;
    return 0;
}
/* Simulation admission only. No hardware arming is implemented. */
int gf_sim_ready(struct gf_lifecycle *s) {
    if (!s->epoch || s->state != GF_PASSIVE) return -1;
    s->state = GF_READY; return 0;
}
int gf_submit(struct gf_lifecycle *s, struct gf_token t) {
    if (s->state != GF_READY || s->exhausted || t.epoch != s->epoch || t.seq != s->expected) {
        increment(&s->rejected); return -1;
    }
    s->pending = t; s->pending_started = 0;
    if (s->expected == UINT32_MAX) s->exhausted = 1; else ++s->expected;
    increment(&s->accepted); s->state = GF_PENDING; return 0;
}
/* Explicit separate observation of a logical controller start. A second
 * start is not permitted for the same accepted token. */
int gf_started(struct gf_lifecycle *s, struct gf_token t) {
    if (s->state != GF_PENDING || !same(s->pending,t) || s->pending_started) {
        gf_fault(s); return -1;
    }
    s->pending_started = 1; increment(&s->started); return 0;
}
int gf_arbitration(struct gf_lifecycle *s, struct gf_token t) {
    if (s->state != GF_PENDING || !same(s->pending,t) || !s->pending_started) {
        gf_fault(s); return -1;
    }
    increment(&s->arbitration); return 0;
}
int gf_finish(struct gf_lifecycle *s, struct gf_token t, enum gf_outcome outcome) {
    if (s->state != GF_PENDING || !same(s->pending,t) || !s->pending_started || outcome != GF_COMPLETED) {
        gf_fault(s); return -1;
    }
    increment(&s->completed); s->state = GF_READY; return 0;
}
#ifdef GF01_TEST
#include <assert.h>
#include <stdio.h>
int main(void) {
    struct gf_lifecycle s = {0};
    assert(gf_sim_ready(&s)==-1); assert(gf_session(&s,1)==0);
    assert(gf_submit(&s,(struct gf_token){1,0})==-1);
    assert(gf_sim_ready(&s)==0);
    for (uint32_t i=0;i<100000;i++) {
        struct gf_token t={1,i};
        assert(gf_submit(&s,t)==0); assert(gf_submit(&s,t)==-1);
        assert(gf_started(&s,t)==0);
        if(i%7==0) assert(gf_arbitration(&s,t)==0);
        assert(gf_finish(&s,t,GF_COMPLETED)==0);
        assert(gf_submit(&s,t)==-1);
    }
    assert(s.accepted==100000 && s.started==100000 && s.completed==100000);
    assert(s.arbitration==14286);
    puts("PASS: 100000 synthetic lifecycle transactions; arbitration is not another start");
    assert(gf_submit(&s,(struct gf_token){1,100000})==0);
    assert(gf_session(&s,2)==-1);
    assert(gf_started(&s,(struct gf_token){1,100000})==0);
    assert(gf_finish(&s,(struct gf_token){1,100000},GF_AMBIGUOUS)==-1);
    assert(s.state==GF_FAULT && gf_sim_ready(&s)==-1);
    assert(gf_session(&s,1)==-1); assert(gf_session(&s,2)==0);
    assert(gf_sim_ready(&s)==0);
    assert(gf_submit(&s,(struct gf_token){1,0})==-1);
    /* Counters are cumulative; per-token start tracking is independent. */
    assert(gf_submit(&s,(struct gf_token){2,0})==0);
    assert(gf_started(&s,(struct gf_token){2,0})==0);
    assert(gf_started(&s,(struct gf_token){2,0})==-1);
    assert(s.state==GF_FAULT);
    puts("PASS: ambiguous completion, stale epoch, second logical start rejected");
    assert(gf_session(&s,3)==0); assert(gf_sim_ready(&s)==0);
    s.expected=UINT32_MAX;
    assert(gf_submit(&s,(struct gf_token){3,UINT32_MAX})==0);
    assert(gf_started(&s,(struct gf_token){3,UINT32_MAX})==0);
    assert(gf_finish(&s,(struct gf_token){3,UINT32_MAX},GF_COMPLETED)==0);
    assert(gf_submit(&s,(struct gf_token){3,0})==-1);
    assert(gf_session(&s,4)==0); assert(gf_sim_ready(&s)==0);
    assert(gf_submit(&s,(struct gf_token){4,0})==0);
    assert(gf_finish(&s,(struct gf_token){4,0},GF_COMPLETED)==-1);
    puts("PASS: sequence exhaustion requires new epoch; premature completion faults");
    return 0;
}
#endif
