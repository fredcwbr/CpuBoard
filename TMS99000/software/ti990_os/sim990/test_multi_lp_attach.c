/* Real simio attachment/CRU tests; temporary files only, no boot or services.
 * Original simulator: Dave Pitts and respective contributors.
 * Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
 */
#include <stdio.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
static unsigned open_calls, port_open_calls;
extern FILE *v911open(char *, char *, int *);
static FILE *counted_v911open(char *name, char *mode, int *fd) {
    port_open_calls++;
    return v911open(name, mode, fd);
}
static FILE *counted_fopen(const char *name, const char *mode) {
    open_calls++;
    return fopen(name, mode);
}
#define fopen counted_fopen
#define v911open counted_v911open
#include "simio.c"
#undef v911open
#undef fopen
extern uint32 memlen;
static unsigned checks, failures;
static const char *root;
static void ck(int ok, const char *what) {
    checks++;
    if (!ok) { failures++; fprintf(stderr, "FAIL: %s [%s]\n", what, view[0]); }
}
static void clear_devices(void) {
    for (int i=0;i<devcnt;i++)
        if (devices[i].fd && devices[i].fd!=DEV_NULL &&
            devices[i].fd!=stdin && devices[i].fd!=stdout) fclose(devices[i].fd);
    memset(devices,0,sizeof(Device)*MAXDEVICES); devcnt=0;
    memset(memory,0,MEMSIZE); memset(view,0,sizeof(view));
    model=10; wpreg=0x9000; memlen=512*1024; mapenabled=0; intrequest=0;
    open_calls=0; port_open_calls=0;
}
static void command(const char *s) {
    char text[2048]; snprintf(text,sizeof(text),"%s",s);
    memset(view,0,sizeof(view)); attachdev(text);
}
static void attach(const char *id, unsigned address, const char *file) {
    char text[2048]; snprintf(text,sizeof(text),"%s >%X 14 %s",id,address,file);
    command(text);
}
static void path(char *out, const char *name) { snprintf(out,1024,"%s/%s",root,name); }
static void sentinel(const char *name) {
    FILE *f=fopen(name,"wb"); if(!f) exit(2);
    if(fwrite("KEEP",1,4,f)!=4 || fclose(f)) exit(2);
}
static void retained(const char *name) {
    char b[5]={0}; FILE *f=fopen(name,"rb");
    ck(f!=NULL,"sentinel still exists");
    if(f) { ck(fread(b,1,5,f)==4 && !memcmp(b,"KEEP",4),"sink not truncated"); fclose(f); }
}
static void rejected(const char *text, const char *sink) {
    Device before[MAXDEVICES]; memcpy(before,devices,sizeof(before));
    int count=devcnt; unsigned opened=open_calls, ports=port_open_calls;
    command(text);
    ck(devcnt==count && !memcmp(before,devices,sizeof(before)),"rejection preserves entire device table");
    ck(open_calls==opened,"rejection precedes fopen");
    ck(port_open_calls==ports,"rejection precedes v911open");
    ck(view[0][0]!=0,"rejection diagnostic");
    if(sink) retained(sink);
}
static void emit(unsigned address, unsigned ch) {
    putreg(12,address);
#ifdef SIM990_LP01_CANDIDATE
    loadcru(0x3209,(~ch)&255);
    setbitzero(0x1e08); setbitone(0x1d08);
#else
    loadcru(0x3209,ch);
#endif
}
int main(int argc, char **argv) {
    if(argc!=2) return 2;
    root=argv[1]; char file[6][1024],name[40],id[10],text[2048],a[1024],b[1024];
    unsigned addresses[]={0x180,0x220,0x240,0x260,0x280,0x2a0};
    clear_devices(); ck(MAXDEVICES==48,"SIM total capacity exactly 48");
    for(unsigned n=0;n<6;n++) {
        snprintf(name,sizeof(name),"LP%02u output.bin",n+1); path(file[n],name);
        snprintf(id,sizeof(id),"p%u",n+1); attach(id,addresses[n],file[n]);
        ck(devcnt==(int)n+1,"numbered LP adds a distinct slot");
        snprintf(name,sizeof(name),"LP%02u",n+1);
        ck(findtype(PRINTER,name)==(int)n,"canonical LPNN lookup");
        ck(finddev(addresses[n])==(int)n,"CRU lookup identifies selected LP");
        ck(devices[n].intlvl==14,"shared IRQ level preserved per device");
    }
    for(unsigned n=0;n<6;n++) {
#ifdef SIM990_LP01_CANDIDATE
        for(unsigned byte=0;byte<256;byte++) emit(addresses[n],(byte+n)&255);
        ck(devices[n].lp01.accepted==256,"per-printer candidate acceptance count");
#else
        emit(addresses[n],'A'+n);
#endif
        fflush(devices[n].fd);
    }
    for(unsigned n=0;n<6;n++) {
        FILE *f=fopen(file[n],"rb"); ck(f!=NULL,"independent sink reader");
        if(!f) continue;
#ifdef SIM990_LP01_CANDIDATE
        for(unsigned byte=0;byte<256;byte++) ck(fgetc(f)==(int)((byte+n)&255),"binary output isolation via real CRU dispatch");
#else
        ck(fgetc(f)==(int)('A'+n),"legacy output isolation via real CRU dispatch");
#endif
        ck(fgetc(f)==EOF,"no cross-printer or duplicate bytes"); fclose(f);
    }
    int oldfd=fileno(devices[0].fd);
    attach("p01",0x180,"NULL");
    ck(devcnt==6 && !strcmp(devices[0].dev,"LP01") && devices[0].fd==DEV_NULL,"p01 aliases p1 without extra slot");
    errno=0; ck(fcntl(oldfd,F_GETFD)==-1 && errno==EBADF,"replacement closes old stream");
    attach("p10",0x300,"NULL"); attach("p99",0x320,"NULL");
    ck(devcnt==8 && findtype(PRINTER,"LP10")>=0 && findtype(PRINTER,"LP99")>=0,"two-digit numbering independent of slot capacity");
    path(a,"legacy-a"); path(b,"legacy-b");
    attach("p",0x500,a); ck(findtype(PRINTER,"PR")>=0,"bare p retains PR identity");
    int count=devcnt; attach("p",0x500,b); ck(devcnt==count,"bare p still replaces PR");
    sentinel(a); snprintf(text,sizeof(text),"p >180 14 %s",a); rejected(text,a);
    const char *bad[]={"p0","p00","p-1","p+1","p100","p001","p1x","p999999999999999999999999999999"};
    for(unsigned n=0;n<sizeof(bad)/sizeof(bad[0]);n++) {
        snprintf(text,sizeof(text),"%s >600 14 %s",bad[n],a); rejected(text,a);
    }
    const char *badargs[]={">181 14",">1000 14","-1 14",">180x 14","> 14",">600 junk",">600 -1",">600 16",">600 1",">600 14x",">600 999999999999999999999999999999999999999"};
    for(unsigned n=0;n<sizeof(badargs)/sizeof(badargs[0]);n++) {
        snprintf(text,sizeof(text),"p8 %s %s",badargs[n],a); rejected(text,a);
    }
    rejected("p8",NULL); rejected("p8 >600 14",NULL);
    memset(name,'a',sizeof(name)-1); name[sizeof(name)-1]=0;
    snprintf(text,sizeof(text),"p8 >600 14 %s%s%s",name,name,name); rejected(text,NULL);
    /* A failed destination open must retain the old working attachment. */
    Device saved=devices[1]; unsigned opened=open_calls;
    snprintf(text,sizeof(text),"p2 >220 14 %s/missing/out",root); command(text);
    ck(devcnt==count && !memcmp(&saved,&devices[1],sizeof(saved)),"failed replacement leaves old stream/state installed");
    ck(open_calls==opened+1 && fcntl(fileno(saved.fd),F_GETFD)!=-1,"failed open does not close previous fd");
    /* Incoming devices must respect LP windows as well: no file/port/worker
       side effects even when the colliding attachment is not a printer. */
    const char *incoming[]={"ci >220 0", "co >220 0", "cr >220 0",
                            "s >220 0", "f0 >200 0", "v0 >220 10"};
    for(unsigned n=0;n<sizeof(incoming)/sizeof(incoming[0]);n++) {
        snprintf(text,sizeof(text),"%s %s",incoming[n],a); rejected(text,a);
    }
    /* A replacement of an unrelated serial identity cannot move onto LP02. */
    snprintf(text,sizeof(text),"s >700 0 NULL"); command(text);
    snprintf(text,sizeof(text),"s >220 0 %s",a); rejected(text,a);
    /* Real existing VDT and floppy alias reservations, without starting workers. */
    clear_devices(); devcnt=1; devices[0].type=VDT911; devices[0].fd=DEV_NULL;
    devices[0].devaddr=0x100; devices[0].cdevaddr=0x110; strcpy(devices[0].dev,"V0");
    snprintf(text,sizeof(text),"p1 >100 14 %s",a); rejected(text,a);
    devices[0].type=FLOPPY; devices[0].devaddr=0x80; devices[0].cdevaddr=0xa0;
    strcpy(devices[0].dev,"F0"); snprintf(text,sizeof(text),"p1 >A0 14 %s",a); rejected(text,a);
    /* Include the two actual implicit host-console slots in capacity tests. */
    clear_devices(); devcnt=2;
    devices[0].type=CONIN; devices[0].fd=stdin; strcpy(devices[0].dev,"CI");
    devices[1].type=CONOUT; devices[1].fd=stdout; strcpy(devices[1].dev,"CO");
    for(unsigned n=1;n<=46;n++) {
        snprintf(id,sizeof(id),"p%u",n); attach(id,n*0x20,"NULL");
        ck(devcnt==(int)n+2,"capacity fills exactly, including CI/CO");
        if(n==45) ck(devcnt==47,"47-slot boundary");
    }
    ck(devcnt==48,"48-slot boundary");
    snprintf(text,sizeof(text),"p47 >700 14 %s",a); rejected(text,a);
    snprintf(text,sizeof(text),"p47 >700 14 %s/not-created",root); rejected(text,NULL);
    snprintf(b,sizeof(b),"%s/not-created",root); ck(access(b,F_OK)!=0,"49th slot creates no file");
    snprintf(text,sizeof(text),"s >700 0 %s",a); rejected(text,a);
    const char *full[]={"v0 >700 10", "cr >740 0", "f0 >700 0",
                        "d0 >F800 13", "m0 >F880 9", "t0 >F900 10"};
    for(unsigned n=0;n<sizeof(full)/sizeof(full[0]);n++) {
        snprintf(text,sizeof(text),"%s %s",full[n],a); rejected(text,a);
    }
    attach("p01",0x20,a); ck(devcnt==48 && devices[2].fd!=DEV_NULL,"replacement allowed at capacity");
    ck(open_calls==1,"only replacement, not rejected additions, opens a sink");
    path(b,"last-slot.bin"); attach("p46",46*0x20,b);
    ck(devcnt==48 && findtype(PRINTER,"LP46")==47 && finddev(46*0x20)==47,
       "last slot has independent identity and real CRU dispatch");
    for(unsigned byte=0;byte<256;byte++) emit(46*0x20,byte);
    fflush(devices[47].fd);
    FILE *last=fopen(b,"rb"); ck(last!=NULL,"last-slot sink readable");
    if(last) {
        for(unsigned byte=0;byte<256;byte++) {
#ifdef SIM990_LP01_CANDIDATE
            ck(fgetc(last)==(int)byte,"last-slot all-byte CRU output");
#else
            unsigned ch=byte&0x7f;
            if(ch==0x0c) ck(fgetc(last)==0x0a,"retained legacy FF prefix at high slot");
            if((ch>0x1f && ch<0x7f) || (ch>7 && ch<13))
                ck(fgetc(last)==(int)ch,"retained legacy filtering at high slot");
#endif
        }
        ck(fgetc(last)==EOF,"last-slot stream has no extra bytes"); fclose(last);
    }
#ifdef SIM990_LP01_CANDIDATE
    /* High-index pending aggregation is adapter-only, not guest dispatch. */
    intsenabled=TRUE; intrequest=0;
    putreg(12,45*0x20); setbitone(0x1d0e);
    putreg(12,46*0x20); setbitone(0x1d0e);
    ck(devices[46].lp01.pending && devices[47].lp01.pending && chkinterrupt(14),
       "last two slots independently contribute printer IRQ14");
    putreg(12,46*0x20); setbitzero(0x1e0f);
    ck(!devices[47].lp01.pending && devices[46].lp01.pending && chkinterrupt(14),
       "last-slot acknowledgment retains other high-slot request");
    putreg(12,45*0x20); setbitzero(0x1e0f);
    ck(!chkinterrupt(14),"last pending acknowledgment clears printer-only level");
    putreg(12,45*0x20); setbitzero(0x1e0e); setbitone(0x1d0e);
    putreg(12,46*0x20); setbitzero(0x1e0e); setbitone(0x1d0e);
    command("p46 >5C0 15 NULL");
    ck(chkinterrupt(14) && devices[46].lp01.pending && !devices[47].lp01.pending,
       "replacement withdraws only its old printer source");
    putreg(12,46*0x20); setbitone(0x1d0e);
    ck(chkinterrupt(15),"replaced last slot can request a different printer-only level");
    command("p45 >5A0 14 NULL");
    ck(!chkinterrupt(14) && chkinterrupt(15),
       "replacing final pending source clears old level without clearing other level");
    Device pending_before=devices[47]; unsigned irq_before=intrequest;
    snprintf(text,sizeof(text),"p46 >5C0 14 %s/missing/irq",root); command(text);
    ck(!memcmp(&pending_before,&devices[47],sizeof(pending_before)) &&
       irq_before==intrequest && chkinterrupt(15),
       "failed pending-source replacement preserves complete state and IRQ");
#endif
    clear_devices();
    printf("{\"checks\":%u,\"failures\":%u,\"maxdevices\":%u,\"candidate\":%s,\"guest_booted\":false}\n",checks,failures,MAXDEVICES,
#ifdef SIM990_LP01_CANDIDATE
        "true"
#else
        "false"
#endif
    );
    return failures?1:0;
}
