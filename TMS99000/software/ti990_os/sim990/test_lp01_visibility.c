/* LP01 attachment/visibility tests. No boot, sockets, threads or live process.
 * TI/Dave Pitts/Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu,
 * GPT-6.1 Sol. Test-only setvbuf failure injection; no production test hook.
 */
#include <stdio.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
static int setup_calls, setup_fail, setup_fd, setup_mode;
static int visibility_setvbuf(FILE *f, char *b, int mode, size_t n) {
    setup_calls++; setup_fd=fileno(f); setup_mode=mode;
    if(setup_fail) { errno=EIO; return -1; }
    return setvbuf(f,b,mode,n);
}
#define setvbuf visibility_setvbuf
#include "simio.c"
#undef setvbuf
static unsigned checks, failures;
static void ck(int yes,const char *what) {
    checks++; if(!yes) { failures++; fprintf(stderr,"FAIL: %s\n",what); }
}
static void clear_devices(void) {
    for(int i=0;i<devcnt;i++) if(devices[i].fd && devices[i].fd!=DEV_NULL) fclose(devices[i].fd);
    memset(devices,0,sizeof(Device)*MAXDEVICES); devcnt=0;
    memset(view,0,sizeof(view)); memset(memory,0,MEMSIZE);
    model=10; wpreg=0x9000; mapenabled=0; intrequest=0;
    setup_calls=setup_fail=0; setup_fd=-1; setup_mode=-1;
}
static void attach_path(const char *path,int type) {
    char command[1024]; snprintf(command,sizeof(command)," >180 14 %s",path);
    attachit(command,type,type==SERIAL?"r+":"w",type==SERIAL?"SE":"PR");
}
#ifdef SIM990_LP01_CANDIDATE
static void emit(unsigned byte) {
    putreg(12,0x180); loadcru(0x3209,(~byte)&255);
    setbitzero(0x1e08); setbitone(0x1d08);
}
static void visible(const char *path,off_t length,unsigned char last) {
    struct stat s; unsigned char b=0; int fd=open(path,O_RDONLY);
    ck(fd>=0,"independent reader opens output");
    if(fd<0)return;
    ck(fstat(fd,&s)==0 && s.st_size==length,"size visible before flush/close");
    ck(pread(fd,&b,1,length-1)==1 && b==last,"byte visible to independent reader");
    close(fd);
}
#endif
int main(int argc,char **argv) {
    if(argc!=3)return 2;
    unsigned char data[3439]; FILE *f=fopen(argv[2],"rb");
    if(!f || fread(data,1,sizeof(data),f)!=sizeof(data) || fgetc(f)!=EOF)return 2;
    fclose(f);
    char a[1024],b[1024],c[1024];
    snprintf(a,sizeof(a),"%s/printer one.out",argv[1]);
    snprintf(b,sizeof(b),"%s/printer two.out",argv[1]);
    snprintf(c,sizeof(c),"%s/serial.out",argv[1]);
    clear_devices(); attach_path(a,PRINTER);
    ck(devcnt==1 && devices[0].fd && devices[0].fd!=DEV_NULL,"real file printer attachment");
#ifdef SIM990_LP01_CANDIDATE
    ck(setup_calls==1 && setup_mode==_IONBF,"candidate printer configured unbuffered once");
    for(unsigned i=0;i<sizeof(data);i++) { emit(data[i]); visible(a,i+1,data[i]); }
    for(unsigned i=0;i<256;i++) { emit(i); visible(a,sizeof(data)+i+1,i); }
    ck(devices[0].lp01.accepted==sizeof(data)+256 && !devices[0].lp01.fault,"all live-capture and binary bytes accepted");
    /* Reopen only the independent reader, never flush/seek the printer stream. */
    unsigned char readback[3695]={0}; int rd=open(a,O_RDONLY);
    ck(rd>=0 && read(rd,readback,sizeof(readback))==sizeof(readback),"independent full read while printer open");
    if(rd>=0)close(rd);
    ck(!memcmp(readback,data,sizeof(data)),"captured VCON output exact before printer close");
    for(unsigned i=0;i<256;i++)ck(readback[sizeof(data)+i]==i,"all binary values preserved");
    int oldfd=fileno(devices[0].fd); attach_path(b,PRINTER);
    ck(setup_calls==2 && devcnt==1,"replacement printer setup once, no extra device");
    errno=0; ck(fcntl(oldfd,F_GETFD)==-1 && errno==EBADF,"successful replacement closes old stream");
    emit('R'); visible(b,1,'R');
    /* Deterministic setup failure: no new entry and newly opened fd closed. */
    clear_devices(); setup_fail=1; attach_path(a,PRINTER);
    ck(setup_calls==1 && devcnt==0,"failed first setup not installed");
    errno=0; ck(fcntl(setup_fd,F_GETFD)==-1 && errno==EBADF,"failed setup closes new stream");
    ck(strstr(view[0],"unbuffered output setup failed")!=NULL,"failed setup has diagnostic");
    clear_devices(); attach_path(a,PRINTER); emit('A');
    Device saved=devices[0]; oldfd=fileno(saved.fd); setup_fail=1; attach_path(b,PRINTER);
    ck(devcnt==1 && !memcmp(&saved,&devices[0],sizeof(saved)),"failed replacement preserves previous device and adapter state");
    ck(fcntl(oldfd,F_GETFD)!=-1,"failed replacement leaves old stream open");
    errno=0; ck(fcntl(setup_fd,F_GETFD)==-1 && errno==EBADF,"failed replacement closes only new stream");
    emit('B'); visible(a,2,'B');
    clear_devices(); attach_path("/dev/full",PRINTER); emit('F');
    ck(devcnt==1 && devices[0].lp01.fault && !devices[0].lp01.accepted,"unbuffered write error immediately faults without acceptance");
#else
    ck(setup_calls==0,"default printer never calls candidate stream setup");
    fputc('D',devices[0].fd);
    struct stat s; ck(stat(a,&s)==0 && s.st_size==0,"default regular-file buffering reproduced");
#endif
    clear_devices(); setup_fail=1; attach_path("NULL",PRINTER);
    ck(devcnt==1 && devices[0].fd==DEV_NULL && setup_calls==0,"NULL sentinel never passed to setvbuf");
    clear_devices(); f=fopen(c,"wb"); if(!f)return 2; fclose(f);
    setup_fail=1; attach_path(c,SERIAL);
    ck(devcnt==1 && devices[0].type==SERIAL && setup_calls==0,"SERIAL attachment unaffected by candidate setup or injection");
    clear_devices();
    printf("{\"checks\":%u,\"failures\":%u,\"candidate\":%s,\"live_process_accessed\":false}\n",checks,failures,
#ifdef SIM990_LP01_CANDIDATE
      "true"
#else
      "false"
#endif
    );
    return failures?1:0;
}
