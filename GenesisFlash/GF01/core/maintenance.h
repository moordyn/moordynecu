/* One-use maintenance ticket, local adapter only. Not authentication. */
#ifndef GF01_MAINTENANCE_H
#define GF01_MAINTENANCE_H
#include <stdint.h>
struct gf_ticket { uint32_t token, seq, issued; uint8_t valid; };
#define GF_LEASE_TICKS 460800UL
static void gf_ticket_clear(struct gf_ticket *t){t->valid=0;}
static int gf_ticket_issue(struct gf_ticket *t,uint32_t token,uint32_t seq,uint32_t now){
    gf_ticket_clear(t);
    if(!token||seq==UINT32_MAX)return -1;
    t->token=token;t->seq=seq+1;t->issued=now;t->valid=1;return 0;
}
static int gf_ticket_take(struct gf_ticket *t,uint32_t token,uint32_t seq,uint32_t now){
    int ok=t->valid&&t->token==token&&t->seq==seq&&(uint32_t)(now-t->issued)<GF_LEASE_TICKS;
    gf_ticket_clear(t);return ok?0:-1;
}
static void gf_ticket_expire(struct gf_ticket *t,uint32_t now){
    if(t->valid&&(uint32_t)(now-t->issued)>=GF_LEASE_TICKS)gf_ticket_clear(t);
}
#endif
