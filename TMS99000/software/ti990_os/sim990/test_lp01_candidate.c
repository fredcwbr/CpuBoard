/* Candidate tests: frozen LPDSR CPU execution + real checkinterrupts/vector/RTWP.
 * No boot, sockets, threads, disk, or live simulator. See LP01-CANDIDATE.md.
 * Academia Co-scientist / Academia.edu, GPT-6.1 Sol; TI/Dave Pitts/F.C.Wilhelms.
 */
#include "simio.c"
#ifndef SIM990_LP01_CANDIDATE
#error Candidate harness requires SIM990_LP01_CANDIDATE
#endif
extern uint16 pcreg,wpreg,statreg;
extern uint32 mpcreg,memlen;
extern uint8 memory[MEMSIZE];
static unsigned checks,failures,deliveries,steps;
static unsigned char image[1086];
static FILE *sink;
static const char *label;
static void ck(int ok,const char *s) {
    checks++;if(!ok) {failures++;fprintf(stderr,"FAIL [%s] %s\n",label,s);}
}
static long size(void) {fflush(sink);fseek(sink,0,SEEK_END);return ftell(sink);}
static void bytes(const unsigned char *s,unsigned n) {
    unsigned char actual[512];long len=size();rewind(sink);
    size_t nr=fread(actual,1,sizeof(actual),sink);fseek(sink,0,SEEK_END);
    ck(len==n && nr==n && !memcmp(actual,s,n),"exact file bytes");
}
static void start(unsigned pc) {pcreg=mpcreg=pc;}
static void reset(const char *s,unsigned mode,unsigned width,const unsigned char *input,unsigned n) {
    if(sink)fclose(sink);sink=tmpfile();if(!sink)exit(2);
    label=s;memset(devices,0,sizeof(Device)*MAXDEVICES);memset(memory,0,MEMSIZE);
    model=10;mapenabled=0;intsenabled=1;idle=0;memlen=512*1024;
    wpreg=0x09b0;statreg=15;intrequest=0;errcrudata=0;devcnt=1;
    devices[0].type=PRINTER;devices[0].devaddr=0x180;devices[0].intlvl=14;devices[0].fd=sink;
    for(unsigned k=0;k<sizeof(image);k++)putmemb(0x5bc0+k,image[k],SRC);
    for(unsigned k=0;k<16;k++)putmem(0x2fbc+2*k,0x8000u>>k,SRC);
    putreg(0,mode);putreg(2,width==8?0x010d:0x000d);putreg(4,0x09f6);
    putreg(6,0x7000);putreg(8,0x8000);putreg(9,0);putreg(10,0x8000+n);putreg(12,0x180);
    putmem(0x09f8,mode,SRC);putmem(0x09fa,n,SRC);putmem(0x09fc,0x8000,SRC);
    putmem(0x0a00,n,SRC);putmem(0x09ee,0x4567,SRC);putmem(0x09f0,0x1111,SRC);
    for(unsigned k=0;k<n;k++)putmemb(0x8000+k,input[k],SRC);
    /* Test-owned vector workspace + RTWP continuation; not a DX10 dispatcher. */
    putmem(14*4,0x0b00,SRC);putmem(14*4+2,0x5e5e,SRC);
    putmem(0x0b00+4*2,0x09f6,SRC);putmem(0x0b00+6*2,0x7000,SRC);
    putmem(0x7000,0x0380,SRC); /* RTWP outside frozen driver, harness glue only. */
    start(0x5d4e);
}
static void step(void) {
    unsigned pc=pcreg,op=getmem(pc,SRC);stepprog();steps++;
    printf("{\"kind\":\"step\",\"case\":\"%s\",\"pc\":%u,\"opcode\":%u,\"next_pc\":%u,\"wp\":%u,\"status\":%u,"
      "\"R8\":%u,\"R9\":%u,\"count\":%u,\"busy\":%u,\"valid\":%u,\"armed\":%u,\"pending\":%u,\"enabled\":%u,"
      "\"generation\":%lu,\"accepted\":%lu,\"irq_requests\":%u,\"output_size\":%ld}\n",
      label,pc,op,pcreg,wpreg,statreg,getreg(8),getreg(9),getmem(0x09fa,SRC),
      devices[0].lp01.busy,devices[0].lp01.valid,devices[0].lp01.armed,devices[0].lp01.pending,
      !!devices[0].intenabled,devices[0].lp01.generation,devices[0].lp01.accepted,(unsigned)intrequest,size());
}
static void until(unsigned pc,unsigned lo,unsigned hi) {
    unsigned n=0;
    while(pcreg!=pc && n++<1000) {
        if(pcreg<lo || pcreg>=hi) {ck(0,"unexpected PC boundary");return;}
        step();
    }
    ck(pcreg==pc,"bounded stop reached");
}
static void service(void) {
    unsigned savedpc=pcreg,savedwp=wpreg,savedst=statreg;
    checkinterrupts();
    ck(pcreg==0x5e5e && wpreg==0x0b00,"real IRQ14 vector delivery");
    if(pcreg!=0x5e5e || wpreg!=0x0b00)return;
    deliveries++;
    ck(getreg(13)==savedwp && getreg(14)==savedpc && getreg(15)==savedst,"CPU saves IRQ context");
    ck(GET_MASK==13,"IRQ14 lowers CPU mask");
    until(0x7000,0x5e5e,0x5e72);step();
    ck(pcreg==savedpc && wpreg==savedwp && statreg==savedst,"RTWP restores interrupted CPU context");
    ck(devices[0].intenabled,"SBZ15 preserves enable");
}
static void run_driver(int irqs) {
    unsigned n=0;
    while(pcreg!=0x5cfc && n++<1000) {
        if(pcreg<0x5d4e || pcreg>=0x5db0) {ck(0,"driver blocked or escaped transfer loop");return;}
        step();if(irqs && (intrequest&(1<<14)))service();
    }
    ck(pcreg==0x5cfc,"actual driver reached end-of-buffer service boundary");
}
static void pulse(unsigned width,unsigned logical) {
    loadcru(width==8?0x3209:0x31c9,(~logical)&255);
    setbitzero(0x1e00|width);setbitone(0x1d00|width);
}
int main(int argc,char **argv) {
    FILE *f;if(argc!=2 || !(f=fopen(argv[1],"rb")))return 2;
    if(fread(image,1,sizeof(image),f)!=sizeof(image)||fgetc(f)!=EOF)return 2;fclose(f);
    const unsigned char in[]="aAzZ 09~",out[]="AAZZ 09~";
    reset("actual-driver-no-IRQ",1,8,in,8);run_driver(0);bytes(out,8);
    ck(getreg(8)==0x8008 && getmem(0x09fa,SRC)==0,"pointer and count progress");
    ck(devices[0].lp01.accepted==8 && !devices[0].lp01.busy,"8 acceptances without enabling IRQ");
    ck(!intrequest,"disabled printer leaves no IRQ request");
    reset("initialization-real-IRQ-then-driver",1,8,in,8);start(0x5ee0);
    until(0x5f3e,0x5ee0,0x5ef6);ck(!size() && devices[0].intenabled,"startup no phantom output");
    ck(intrequest&(1<<14),"initial-ready request");service();ck(!intrequest,"initial-ready ack clears request");
    start(0x5d4e);run_driver(1);bytes(out,8);
    ck(!intrequest && !devices[0].lp01.pending,"completion interrupts acknowledged");
    ck(getreg(8)==0x8008 && !getmem(0x09fa,SRC),"IRQ-enabled driver buffer progress");
    /* Actual driver width/folding variants, not post-gate entry. */
    for(unsigned mode=1;mode<=5;mode+=2)for(unsigned w=7;w<=8;w++) {
        reset("actual-driver-width-fold-variants",mode,w,in,8);run_driver(0);
        bytes(mode&4?in:out,8);ck(devices[0].lp01.accepted==8,"variant acceptance count");
    }
    /* Startup IRQ delivery at every cut of the real 8-bit transfer pulse. */
    const unsigned cuts[]={0x5d82,0x5d84,0x5d86,0x5d88,0x5d8a};
    for(unsigned k=0;k<5;k++) {
        reset("pulse-instruction-boundary-IRQ",1,8,in,1);setbitone(0x1d0e);
        until(cuts[k],0x5d4e,0x5d8c);service();run_driver(1);bytes((const unsigned char *)"A",1);
        ck(devices[0].lp01.accepted==1 && !intrequest && !devices[0].lp01.armed,"pulse survives IRQ cut once");
    }
    /* API sweep: raw data, wrong bit, idle writes, no LDCR output, stale EQ. */
    for(unsigned w=7;w<=8;w++) {
        unsigned char expected[256];unsigned n=1u<<w;
        reset("all-wire-values-and-pulse-safety",1,w,in,1);
        setbitone(0x1d07);setbitone(0x1d08);ck(!size(),"idle-high startup writes do not print");
        for(unsigned v=0;v<n;v++) {
            expected[v]=v;unsigned inst=w==8?0x3209:0x31c9;
            statreg=0x200f;testbit(0x1f0d);ck(!(statreg&0x2000),"ready clears stale EQ");
            loadcru(inst,(~v)&255);ck(size()==v && devices[0].lp01.data==v,"LDCR only latches recovered data");
            statreg=15;testbit(0x1f0d);ck(statreg&0x2000,"busy sets EQ");
            loadcru(inst,v);ck(devices[0].lp01.data==v,"busy LDCR cannot replace latch");
            setbitzero(0x1e00|(w==8?7:8));setbitone(0x1d00|w);
            ck(size()==v,"wrong strobe bit cannot accept data");
            setbitzero(0x1e00|w);ck(size()==v,"low edge does not emit in selected policy");
            setbitone(0x1d00|w);setbitone(0x1d00|w);setbitzero(0x1e00|w);setbitone(0x1d00|w);
            ck(size()==v+1 && devices[0].lp01.accepted==v+1,"one high-edge acceptance, no duplicates");
        }
        bytes(expected,n);
    }
    reset("IRQ-mask-disable-enable",1,8,in,1);statreg=13;setbitone(0x1d0e);
    unsigned pc=pcreg;checkinterrupts();ck(pcreg==pc && intrequest&(1<<14),"CPU mask retains pending request");
    statreg=15;intsenabled=0;checkinterrupts();ck(pcreg==pc,"global disable prevents delivery");
    intsenabled=1;service();ck(!intrequest,"reenabled CPU delivers and acks");
    setbitzero(0x1e0e);pulse(8,'Q');ck(!intrequest && devices[0].lp01.pending,"disabled completion retained locally");
    setbitone(0x1d0e);service();ck(!intrequest && devices[0].lp01.accepted==1,"enable delivers retained completion");
    /* Generation race: deliver initial-ready IRQ, then complete a previously
       armed pulse before its SBZ15 executes; later completion must survive. */
    reset("later-completion-survives-earlier-ack",1,8,in,1);setbitone(0x1d0e);
    loadcru(0x3209,(~'R')&255);setbitzero(0x1e08);
    pc=pcreg;checkinterrupts();ck(pcreg==0x5e5e,"first generation vectors");deliveries++;
    setbitone(0x1d08);until(0x7000,0x5e5e,0x5e72);step();
    ck(pcreg==pc && devices[0].lp01.pending && intrequest&(1<<14),"later generation remains requested after earlier ack");
    service();ck(!intrequest && !devices[0].lp01.pending,"later generation gets separate delivery/ack");
    reset("device-and-SERIAL-isolation",1,8,in,1);
    FILE *other=tmpfile(),*serial=tmpfile();if(!other||!serial)return 2;
    devcnt=3;devices[1].type=PRINTER;devices[1].devaddr=0x1a0;devices[1].intlvl=13;devices[1].fd=other;
    devices[2].type=SERIAL;devices[2].devaddr=0x1c0;devices[2].intlvl=12;devices[2].fd=serial;
    pulse(8,'P');putreg(12,0x1a0);pulse(7,'B');
    fflush(other);rewind(other);ck(fgetc(other)=='B' && fgetc(other)==EOF,"second printer own stream");
    ck(devices[0].lp01.accepted==1 && devices[1].lp01.accepted==1,"per-device state isolation");
    putreg(12,0x1c0);loadcru(0x3209,'S');fflush(serial);rewind(serial);
    ck(fgetc(serial)=='S' && fgetc(serial)==EOF,"SERIAL not inverted or strobed");
    testbit(0x1f0d);ck(statreg&0x2000,"SERIAL TB13 retains baseline polarity");
    setbitone(0x1d0e);ck(devices[2].intenabled && intrequest&(1<<12),"SERIAL interrupt enable unchanged");
    setbitzero(0x1e0f);ck(intrequest&(1<<12),"SERIAL SBZ15 unchanged");
    putreg(12,0x180);setbitzero(0x1e0f);ck(intrequest&(1<<12),"printer ack preserves unrelated SERIAL IRQ");
    setbitone(0x1d0e);putreg(12,0x1a0);devices[1].intlvl=14;setbitone(0x1d0e);
    putreg(12,0x180);setbitzero(0x1e0f);ck(intrequest&(1<<14),"same-level second printer request preserved");
    putreg(12,0x1a0);setbitzero(0x1e0f);ck(!(intrequest&(1<<14)),"last printer ack clears shared printer request");
    fclose(other);fclose(serial);
    reset("null-output-fault",1,8,in,1);devices[0].fd=DEV_NULL;pulse(8,'X');
    ck(devices[0].lp01.fault && !devices[0].lp01.accepted,"missing stream does not report successful acceptance");
    testbit(0x1f0d);ck(statreg&0x2000,"output fault inhibits ready");
    printf("{\"kind\":\"summary\",\"checks\":%u,\"failures\":%u,\"real_irq_deliveries\":%u,\"steps\":%u,\"live_acceptance\":false}\n",checks,failures,deliveries,steps);
    fclose(sink);return failures?1:0;
}
