/* Offline baseline only: real CPU + real CRU, no production patches.
 * Frederico Carlos Wilhelms: preserved evidence; Dave Pitts: simulator;
 * TI: LPDSR; Academia Co-scientist / Academia.edu, GPT-6.1 Sol: harness.
 * Include the real dispatch for read-only access to its request bitmap.
 * Macro-renamed callbacks below observe operations; none changes their data.
 */
#define testbit lp_real_testbit
#define setbitone lp_real_setbitone
#define setbitzero lp_real_setbitzero
#define loadcru lp_real_loadcru
#include "simio.c"
#undef testbit
#undef setbitone
#undef setbitzero
#undef loadcru

extern uint16 pcreg, wpreg, statreg;
extern uint32 mpcreg, memlen;
extern uint8 memory[MEMSIZE];
extern int model, mapenabled, intsenabled;
static unsigned checks, failures, events, loads;
static unsigned char image[1086];
static FILE *sink;
static const char *case_name;
static const char *event_name;
static unsigned event_arg, event_count, event_data;
static char sequence[256];

static void check(int ok, const char *what) {
    checks++;
    if (!ok) {
        failures++;
        fprintf(stderr,"FAIL [%s]: %s\n",case_name,what);
    }
}
static void note(const char *op, unsigned arg, unsigned count, unsigned data) {
    size_t n = strlen(sequence);
    events++; event_name=op; event_arg=arg; event_count=count; event_data=data;
    if (n < sizeof(sequence)-24)
        snprintf(sequence+n,sizeof(sequence)-n,"%s%u;",op,arg);
}
void testbit(uint16 i) { note("TB",i&255,0,0); lp_real_testbit(i); }
void setbitone(uint16 i) { note("SBO",i&255,0,0); lp_real_setbitone(i); }
void setbitzero(uint16 i) { note("SBZ",i&255,0,0); lp_real_setbitzero(i); }
void loadcru(uint16 i,uint16 d) {
    loads++; note("LDCR",0,(i>>6)&15,d); lp_real_loadcru(i,d);
}
static long output_size(void) {
    if (fflush(sink) || fseek(sink,0,SEEK_END)) { perror("output stream"); exit(2); }
    return ftell(sink);
}
static void output_hex(char *out,size_t cap) {
    unsigned char b[128];size_t n,k;
    output_size(); rewind(sink); n=fread(b,1,sizeof(b),sink);
    for(k=0;k<n && 2*k+2<cap;k++) snprintf(out+2*k,cap-2*k,"%02X",b[k]);
    out[2*k]=0; if(fseek(sink,0,SEEK_END)) exit(2);
}
static void reset_case(const char *name, unsigned mode, unsigned r2) {
    if(sink) fclose(sink);
    sink=tmpfile(); if(!sink) {perror("tmpfile");exit(2);}
    case_name=name;events=loads=0;sequence[0]=0;
    memset(devices,0,sizeof(Device)*MAXDEVICES);
    memset(memory,0,MEMSIZE);
    model=10;mapenabled=0;intsenabled=1;memlen=512*1024;
    wpreg=0x09b0;statreg=0x000f;pcreg=mpcreg=0;
    devcnt=1;devices[0].type=PRINTER;devices[0].devaddr=0x180;
    devices[0].intlvl=14;devices[0].fd=sink;
    intrequest=0;errcrudata=0;
    /* Use memory access routines: host memory storage need not be big endian. */
    for(unsigned k=0;k<sizeof(image);k++) putmemb(0x5bc0+k,image[k],SRC);
    /* R0 holds the mode flag at the diagnostic post-gate entry. */
    putreg(0,mode);putreg(2,r2);putreg(4,0x09f6);putreg(6,0x7000);
    putreg(8,0x8000);putreg(9,0);putreg(10,0x8002);putreg(12,0x180);
    putmem(0x09f8,mode,SRC);putmem(0x09fa,2,SRC);
    putmem(0x09fc,0x8000,SRC);putmem(0x09fe,0,SRC);
    putmem(0x0a00,2,SRC);putmem(0x09ee,0x4567,SRC);putmem(0x09f0,0x1111,SRC);
    for(unsigned k=0;k<16;k++) putmem(0x2fbc+2*k,0x8000u>>k,SRC);
    putmemb(0x8000,'a',SRC);putmemb(0x8001,'z',SRC);
}
static void start(unsigned pc) {pcreg=mpcreg=pc;}
static void step(void) {
    unsigned pc=pcreg,word=getmem(pcreg,SRC),irq=intrequest;
    long before=output_size();char hex[257];
    event_name="NONE";event_arg=event_count=event_data=0;
    stepprog();output_hex(hex,sizeof(hex));
    printf("{\"kind\":\"step\",\"case\":\"%s\",\"pc\":%u,\"opcode\":%u,"
           "\"next_pc\":%u,\"R2\":%u,\"R4\":%u,\"R8\":%u,\"R9\":%u,\"R10\":%u,\"R12\":%u,"
           "\"EQ\":%u,\"event\":\"%s\",\"displacement\":%u,\"count\":%u,\"data\":%u,"
           "\"intenabled\":%u,\"irq_before\":%u,\"irq_after\":%u,"
           "\"output_size_before\":%ld,\"output_hex\":\"%s\","
           "\"ready_busy\":null,\"latch_valid\":null,\"strobe_state\":null,"
           "\"device_pending\":null,\"accepted_character_count\":null,\"cpu_delivery\":\"not_scheduled\"}\n",
           case_name,pc,word,pcreg,getreg(2),getreg(4),getreg(8),getreg(9),getreg(10),getreg(12),
           !!(statreg&0x2000),event_name,event_arg,event_count,event_data,
           !!devices[0].intenabled,irq,(unsigned)intrequest,before,hex);
}
static void until(unsigned stop, unsigned lo, unsigned hi) {
    unsigned n=0;
    while(pcreg!=stop && n++<100) {
        if(pcreg<lo || pcreg>=hi) {check(0,"unexpected snippet boundary");return;}
        step();
    }
    check(pcreg==stop,"snippet reaches declared boundary within 100 instructions");
}
static void finding(const char *text) {
    printf("{\"kind\":\"known_incompatibility\",\"case\":\"%s\",\"detail\":\"%s\"}\n",case_name,text);
}
int main(int argc,char **argv) {
    FILE *f;unsigned c;
    if(argc!=2 || !(f=fopen(argv[1],"rb"))) {fprintf(stderr,"expected frozen LPDSR path\n");return 2;}
    if(fread(image,1,sizeof(image),f)!=sizeof(image) || fgetc(f)!=EOF) {fclose(f);return 2;} fclose(f);
    case_name="P00";
    const unsigned pairs[][2]={{0x5d60,0x1f0d},{0x5d62,0x134f},{0x5d7a,0x0549},
      {0x5d82,0x3209},{0x5d84,0x1e08},{0x5d86,0x1000},{0x5d88,0x1d08},
      {0x5d8c,0x31c9},{0x5d8e,0x1e07},{0x5d92,0x1d07},
      {0x5eea,0x1e0f},{0x5eec,0x1d0e},{0x5eee,0x1d09},{0x5ef0,0x1d07},
      {0x5ef2,0x1d08},{0x5e6e,0x1e0f},{0x5e70,0x0456}};
    for(c=0;c<sizeof(pairs)/sizeof(pairs[0]);c++) {
        unsigned off=pairs[c][0]-0x5bc0;
        check(((image[off]<<8)|image[off+1])==pairs[c][1],"frozen opcode");
    }
    if(failures)return 1;
    for(c=0;c<2;c++) {
        reset_case("P01-mode",c,0x010d);start(0x5d4e);
        step();step();step();check(pcreg==(c?0x5d60:0x5d58),"mode branch");
    }
    for(c=0;c<2;c++) {
        reset_case(c?"P02-EQ-initial-set":"P02-EQ-initial-clear",1,0x010d);
        statreg=c?0x200f:0x000f;start(0x5d60);
        until(0x5e02,0x5d60,0x5d64);
        check(!!(statreg&0x2000),"TB13 sets EQ");check(loads==0,"no LDCR reached");
        check(getreg(8)==0x8000 && getmem(0x09fa,SRC)==2,"no buffer consumed");
        check(output_size()==0,"no printer bytes");
        check(getreg(12)==0x180,"R12 unchanged");
        finding("Parallel ready gate exits before character load; baseline failure reproduced, not repaired.");
    }
    reset_case("P02-through-mode-and-gate",1,0x010d);start(0x5d4e);
    until(0x5e02,0x5d4e,0x5d64);
    check(!loads && !output_size() && getreg(8)==0x8000,"mode through gate consumes no data");
    reset_case("P04-initialization",1,0x010d);start(0x5ee0);
    until(0x5f3e,0x5ee0,0x5ef6);
    check(!strcmp(sequence,"SBZ15;SBO14;SBO9;SBO7;SBO8;"),"exact initialization writes");
    check(devices[0].intenabled && (intrequest&(1<<14)),"SBO14 enables and requests startup IRQ");
    check(!output_size() && !loads,"no phantom startup output");
    /* Carry the naturally raised startup IRQ into the actual LPINT snippet.
       stepprog does not schedule IRQ delivery: explicit entry is diagnostic only. */
    case_name="P08-baseline-explicit-LPINT-entry";start(0x5e5e);
    until(0x7000,0x5e5e,0x5e72);
    check(getmem(0x09f0,SRC)==0x4567,"LPINT timing copy");
    check(devices[0].intenabled && (intrequest&(1<<14)),"SBZ15 leaves request pending in baseline");
    finding("Actual SBZ15 acknowledgment leaves the startup IRQ14 request set in baseline dispatch.");
    /* Data-path diagnostics enter AFTER the blocked gate. No EQ override or
       guest patch: these are NOT reachable end-to-end acceptance runs. */
    const unsigned char inputs[]={'a','A','z','Z',' ','0','9','~',0x60,0x7b,0,13,10,12,0x7f,0x80,0xff};
    for(unsigned mode=1;mode<=5;mode+=2) for(unsigned width=7;width<=8;width++)
    for(c=0;c<sizeof(inputs);c++) {
        char name[96];unsigned ch=inputs[c];
        unsigned logical=(!(mode&4) && ch>='a' && ch<='z')?ch-32:ch;
        unsigned wire=(~logical)&255;
        snprintf(name,sizeof(name),"sequence-only-after-gate-mode%u-width%u-input%02X",mode,width,ch);
        reset_case(name,mode,width==8?0x010d:0x000d);start(0x5d64);
        putmemb(0x8000,ch,SRC);
        until(width==8?0x5d82:0x5d8c,0x5d64,0x5d8e);
        check((getreg(9)>>8)==wire,"CPU folding and INV byte oracle");
        step();
        check(loads==1 && event_count==width && event_data==wire,"real CPU LDCR count/data");
        check(event_arg==0,"LDCR base displacement");
        char hex[257],expected[5];unsigned filtered=wire&127;
        if((filtered>31 && filtered<127)||(filtered>7 && filtered<13)) snprintf(expected,sizeof(expected),"%02X",filtered);
        else expected[0]=0;
        /* For these transformed vectors no baseline form-feed special case occurs. */
        output_hex(hex,sizeof(hex));check(!strcmp(hex,expected),"baseline immediate-output byte oracle");
        unsigned e=events;step();step();check(events==e+1,"NOP has no CRU event");step();
        check(pcreg==(width==8?0x5d8a:0x5d94),"pulse boundary");
        output_hex(hex,sizeof(hex));check(!strcmp(hex,expected),"strobes do not alter baseline output");
        check(strstr(sequence,width==8?"LDCR0;SBZ8;SBO8;":"LDCR0;SBZ7;SBO7;")!=NULL,"exact pulse trace");
    }
    reset_case("API-printer-serial-control",1,0x010d);
    for(unsigned type=0;type<2;type++) {
        devices[0].type=type?SERIAL:PRINTER;
        for(unsigned bit=11;bit<=14;bit++) if(bit!=12) {
            statreg=0xf;testbit(0x1f00|bit);check(!!(statreg&0x2000),"baseline TB11/13/14 EQ");
        }
        setbitone(0x1d0e);check(devices[0].intenabled,"API SBO14 enable");
        setbitzero(0x1e0f);check(devices[0].intenabled && (intrequest&(1<<14)),"API SBZ15 no ack");
        setbitzero(0x1e0e);check(!devices[0].intenabled && !(intrequest&(1<<14)),"API SBZ14 disable/clear");
    }
    printf("{\"kind\":\"summary\",\"checks\":%u,\"failures\":%u,\"baseline_reproduced\":%s,\"compatibility_accepted\":false}\n",checks,failures,failures?"false":"true");
    fclose(sink);return failures?1:0;
}
