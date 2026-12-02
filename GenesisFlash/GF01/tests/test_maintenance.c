#include <assert.h>
#include <stdio.h>
#include "maintenance.h"
int main(void){struct gf_ticket t={0};
  for(uint32_t i=1;i<100001;i++){
    assert(!gf_ticket_issue(&t,i,i,100));
    gf_ticket_expire(&t,101);
    assert(!gf_ticket_take(&t,i,i+1,102));
    assert(gf_ticket_take(&t,i,i+1,102));
  }
  assert(gf_ticket_issue(&t,0,1,0));assert(gf_ticket_issue(&t,1,UINT32_MAX,0));
  assert(!gf_ticket_issue(&t,1,1,0));assert(gf_ticket_take(&t,2,2,1));assert(gf_ticket_take(&t,1,2,1));
  assert(!gf_ticket_issue(&t,1,1,0));assert(gf_ticket_take(&t,1,3,1));
  assert(!gf_ticket_issue(&t,1,1,0));gf_ticket_expire(&t,GF_LEASE_TICKS);assert(gf_ticket_take(&t,1,2,GF_LEASE_TICKS));
  assert(!gf_ticket_issue(&t,1,1,UINT32_MAX-10));assert(!gf_ticket_take(&t,1,2,5));
  puts("PASS: 100000 one-use tickets, wrong token/sequence, expiry and timer wrap");return 0;}
