/* W2 production mux48 codec/boundary/overload tests; synthetic bytes only.
 * Academia Co-scientist / Academia.edu, GPT-6.1 Sol; Frederico's direction.
 * Also a binary pipe peer for Python/C interoperability (not a guest boot).
 */
#include "ti990_mux.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static unsigned checks, failures;
#define CHECK(x) do { checks++; if (!(x)) { failures++; fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); } } while (0)
typedef struct stream { unsigned char tx[65536], rx[4096]; size_t nt, nr, pos; } stream_t;
static stream_t s;
static ti990_mux_t m;
static void tx(void *ctx, uint8_t b) { stream_t *p=ctx; if(p->nt<sizeof(p->tx)) p->tx[p->nt++]=b; }
static int rx(void *ctx) { stream_t *p=ctx; return p->pos<p->nr ? p->rx[p->pos++] : -1; }
static void fresh(void) { memset(&s,0,sizeof(s)); ti990_mux_init(&m,tx,rx,&s); }
static void one(uint8_t b) { s.nr=1; s.pos=0; s.rx[0]=b; ti990_mux_poll_rx(&m); }
static void reset_link_once(void *ctx) {
    (void)ctx;
    if (m.link_epoch == 0u) ti990_mux_transport_reset(&m);
}
static void select_ep(unsigned ep) { one(0x1d); one((uint8_t)(0x30+ep)); }

static int selftest(void) {
    fresh();
    CHECK(TI990_MUX_CHANNELS==48);
    CHECK(!ti990_mux_send(&m,48,1)); CHECK(s.nt==0);
    CHECK(ti990_mux_receive(&m,48)==-1);
    for (unsigned ep=0;ep<48;ep++) for(unsigned b=0;b<256;b++) CHECK(ti990_mux_send(&m,(uint8_t)ep,(uint8_t)b));
    size_t pos=0;
    for(unsigned ep=0;ep<48;ep++) {
        CHECK(s.tx[pos++]==0x1d); CHECK(s.tx[pos++]==0x30+ep);
        for(unsigned b=0;b<256;b++) { if(b==0x1d) CHECK(s.tx[pos++]==0x1d); CHECK(s.tx[pos++]==b); }
    }
    CHECK(pos==s.nt);
    /* Byte-fragmented receive: every value on every endpoint, no cross-routing. */
    for(unsigned ep=0;ep<48;ep++) {
        select_ep(ep);
        for(unsigned b=0;b<256;b++) {
            if(b==0x1d) one(0x1d);
            one((uint8_t)b);
            CHECK(ti990_mux_receive(&m,(uint8_t)ep)==(int)b);
            for(unsigned other=0;other<48;other++) CHECK(ti990_mux_receive(&m,(uint8_t)other)==-1);
        }
    }
    /* Invalid 49th selector quarantines payload instead of contaminating last peer. */
    select_ep(48); one('X'); one(0x1d); one(0x1d);
    CHECK(m.invalid_selectors==1); CHECK(ti990_mux_receive(&m,47)==-1);
    select_ep(47); one('Y'); CHECK(ti990_mux_receive(&m,47)=='Y');
    /* Full FIFO stops raw reads, retains the blocked byte, resumes without loss. */
    fresh(); select_ep(47);
    memset(s.rx,'a',80); s.rx[80]=0x1d; s.rx[81]='0'; s.rx[82]='P';
    s.nr=83; s.pos=0; ti990_mux_poll_rx(&m);
    CHECK(m.ch[47].rx_stalls==1 && m.rx_stalled && s.pos==64);
    size_t blocked_pos=s.pos; ti990_mux_poll_rx(&m); CHECK(s.pos==blocked_pos);
    unsigned received=0;
    for(unsigned i=0;i<100;i++) {
        if(ti990_mux_receive(&m,47)=='a') received++;
        ti990_mux_poll_rx(&m);
    }
    CHECK(received==80 && !m.rx_stalled);
    CHECK(ti990_mux_receive(&m,0)=='P');
    /* No synthetic CRU devices allocated for transport endpoints10..47. */
    size_t nt=s.nt;
    ti990_mux_cru_write(&m,0x0180u,1);
    CHECK(s.nt==nt); CHECK(m.ch[10].uart.tx_cb==NULL);
    /* Reconnect is a transport boundary, not a guest reset or byte replay. */
    select_ep(47); one('Q'); one(0x1d); m.panel_leds=0x1234; m.lp[0].irq_pending=true;
    ti990_mux_transport_reset(&m);
    CHECK(!m.rx_in_esc && m.rx_active_ch==0); CHECK(ti990_mux_receive(&m,47)==-1);
    CHECK(m.panel_leds==0x1234 && m.lp[0].irq_pending);
    s.nt=0; CHECK(ti990_mux_send(&m,0,'N'));
    CHECK(s.nt==3 && s.tx[0]==0x1d && s.tx[1]=='0' && s.tx[2]=='N');
    /* Per-device reset also clears its held pre-reset byte. */
    fresh(); select_ep(1); memset(s.rx,'v',100); s.nr=100; s.pos=0;
    ti990_mux_poll_rx(&m); CHECK(m.rx_stalled);
    ti990_mux_reset_v911(&m,0); s.nr=s.pos; ti990_mux_poll_rx(&m);
    CHECK(!m.rx_stalled && ti990_mux_receive(&m,1)==-1);
    fresh(); select_ep(5); memset(s.rx,'e',100); s.nr=100; s.pos=0;
    ti990_mux_poll_rx(&m); CHECK(m.rx_stalled);
    ti990_mux_cru_write(&m,(uint16_t)(0x0B80u+31u),1);
    s.nr=s.pos; ti990_mux_poll_rx(&m);
    CHECK(!m.rx_stalled && ti990_mux_receive(&m,5)==-1);
    /* Link polling must recover even when full FIFO prevents every raw read. */
    fresh(); select_ep(47); memset(s.rx,'x',80); s.nr=80; s.pos=0;
    ti990_mux_poll_rx(&m); CHECK(m.rx_stalled && s.pos==64);
    m.link_poll=reset_link_once;
    s.rx[0]=0x1d; s.rx[1]='0'; s.rx[2]='R'; s.nr=3; s.pos=0;
    ti990_mux_poll_rx(&m); CHECK(!m.rx_stalled && m.link_epoch==1);
    CHECK(ti990_mux_receive(&m,0)=='R' && ti990_mux_receive(&m,47)==-1);
    /* Continuous source cannot monopolize one polling invocation. */
    fresh(); s.nr=1000;
    for(unsigned i=0;i<1000;i++) s.rx[i]=(i%2u)?'0':0x1d;
    ti990_mux_poll_rx(&m); CHECK(s.pos==256);

    /* Priority 3: Queue-wait statistics (no-wait, sustained-full, drain/retry,
     * independent endpoints, snapshot/reset, transport-reset preservation, u32 saturation). */
    fresh();
    ti990_mux_queue_stats_t qs;
    ti990_mux_snapshot_queue_stats(&m, &qs);
    CHECK(qs.hol_wait_episodes==0 && qs.hol_wait_polls==0 && !qs.rx_stalled_now);
    select_ep(47);
    memset(s.rx, 'q', 70); s.nr=70; s.pos=0;
    ti990_mux_poll_rx(&m); /* Enters blocked episode #1 on ep 47 */
    ti990_mux_snapshot_queue_stats(&m, &qs);
    CHECK(qs.rx_stalled_now && qs.held_rx_ch==47);
    CHECK(qs.hol_wait_episodes==1 && qs.hol_wait_polls==0);
    CHECK(qs.ep_wait_episodes[47]==1 && qs.ep_wait_polls[47]==0);
    /* 5 repeated polls while still full increment wait_polls, NOT episode count! */
    for (int p=0; p<5; p++) ti990_mux_poll_rx(&m);
    ti990_mux_snapshot_queue_stats(&m, &qs);
    CHECK(qs.hol_wait_episodes==1 && qs.hol_wait_polls==5);
    CHECK(qs.ep_wait_episodes[47]==1 && qs.ep_wait_polls[47]==5);
    CHECK(qs.ep_wait_episodes[10]==0 && qs.ep_wait_polls[10]==0);
    /* Drain ep 47 completely so remaining 7 bytes fit without re-stalling, then stall independently on ep 10 -> episode #2 */
    while (ti990_mux_receive(&m, 47) >= 0) {}
    ti990_mux_poll_rx(&m);
    while (ti990_mux_receive(&m, 47) >= 0) {}
    CHECK(!m.rx_stalled);
    select_ep(10);
    memset(s.rx, 'w', 70); s.nr=70; s.pos=0;
    ti990_mux_poll_rx(&m);
    ti990_mux_poll_rx(&m);
    ti990_mux_snapshot_queue_stats(&m, &qs);
    CHECK(qs.hol_wait_episodes==2 && qs.hol_wait_polls==6);
    CHECK(qs.ep_wait_episodes[47]==1 && qs.ep_wait_episodes[10]==1 && qs.ep_wait_polls[10]==1);
    /* Transport reset preserves cumulative stats; explicit reset zeroes them */
    ti990_mux_transport_reset(&m);
    ti990_mux_snapshot_queue_stats(&m, &qs);
    CHECK(qs.hol_wait_episodes==2 && qs.hol_wait_polls==6 && !qs.rx_stalled_now);
    ti990_mux_reset_queue_stats(&m);
    ti990_mux_snapshot_queue_stats(&m, &qs);
    CHECK(qs.hol_wait_episodes==0 && qs.hol_wait_polls==0 && qs.ep_wait_episodes[10]==0);
    /* Saturating uint32_t overflow policy (never wraps to 0) */
    m.rx_hol_wait_episodes = UINT32_MAX;
    m.rx_hol_wait_polls = UINT32_MAX;
    m.ch[12].rx_stalls = UINT32_MAX;
    m.ch[12].rx_wait_polls = UINT32_MAX;
    select_ep(12);
    memset(s.rx, 's', 70); s.nr=70; s.pos=0;
    ti990_mux_poll_rx(&m);
    ti990_mux_poll_rx(&m);
    ti990_mux_snapshot_queue_stats(&m, &qs);
    CHECK(qs.hol_wait_episodes==UINT32_MAX && qs.hol_wait_polls==UINT32_MAX);
    CHECK(qs.ep_wait_episodes[12]==UINT32_MAX && qs.ep_wait_polls[12]==UINT32_MAX);

    printf("W2 MUX48: %u checks, %u failures; host sizeof(mux)=%zu sizeof(channel)=%zu\n",checks,failures,sizeof(m),sizeof(m.ch[0]));
    return failures ? 1:0;
}

int main(int argc,char **argv) {
    if(argc==1) return selftest();
    fresh();
    if(strcmp(argv[1],"encode")==0 || strcmp(argv[1],"six-lp")==0) {
        int ep,b;
        bool lp_mode=strcmp(argv[1],"six-lp")==0;
        if(lp_mode) for(unsigned i=0;i<6;i++) {
            uint16_t base=i==0?0x00c0u:(uint16_t)(0x0110u+(i-1)*0x10u);
            if(!ti990_mux_configure_lp(&m,(uint8_t)i,base,(uint8_t)(9+i),14,true)) return 3;
        }
        while((ep=getchar())!=EOF) {
            if((b=getchar())==EOF) return 4;
            if(lp_mode) {
                if(ep>=6) return 2;
                for(unsigned bit=0;bit<8;bit++) ti990_mux_cru_write(&m,(uint16_t)(m.lp[ep].cru_bit_base+bit),(uint8_t)((b>>bit)&1));
            } else if(!ti990_mux_send(&m,(uint8_t)ep,(uint8_t)b)) return 2;
            fwrite(s.tx,1,s.nt,stdout); s.nt=0;
        }
    } else if(strcmp(argv[1],"decode")==0) {
        int b;
        while((b=getchar())!=EOF) {
            one((uint8_t)b);
            for(unsigned ep=0;ep<48;ep++) {
                int value;
                while((value=ti990_mux_receive(&m,(uint8_t)ep))>=0) { putchar((int)ep); putchar(value); }
            }
        }
    } else return 5;
    return ferror(stdin)||ferror(stdout)?6:0;
}
