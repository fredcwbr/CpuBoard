/* Bounded real monitor-command tests: no main(), clock, worker or guest launch.
 * Dave Pitts and original simulator contributors retain their source notices.
 * Frederico Carlos Wilhelms; Academia Co-scientist / Academia.edu, GPT-6.1 Sol.
 */
#define main sim990_test_unused_main
#include "sim990.c"
#undef main
#include <unistd.h>
static unsigned checks, failures;
static void ck(int ok, const char *what) {
    checks++;
    if (!ok) { failures++; fprintf(stderr,"FAIL monitor capacity: %s\n",what); }
}
static void command(const char *text) {
    memset(view,0,sizeof(view));
    snprintf(input,sizeof(input),"%s",text);
    ck(docommand(TRUE)==NULL_ACTION,"attachment/list command does not run guest");
}
int main(void) {
    char text[256], filename[80];
    model=10; memlen=512*1024; mapenabled=0; intsenabled=TRUE;
    memset(devices,0,sizeof(devices)); devcnt=2;
    devices[0].type=CONIN; devices[0].fd=stdin;
    strcpy(devices[0].dev,"CI"); strcpy(devices[0].file,"stdin");
    devices[1].type=CONOUT; devices[1].fd=stdout;
    strcpy(devices[1].dev,"CO"); strcpy(devices[1].file,"stdout");
    for (unsigned n=1;n<=46;n++) {
        snprintf(text,sizeof(text),"a p%u >%X 14 NULL",n,n*0x20);
        command(text);
        ck(devcnt==(int)n+2,"real monitor attaches through final slot");
    }
    ck(!strncmp(view[48],"LP46",4),"last slot enumerated in real monitor");
    command("a p47 >700 14 NULL");
    ck(devcnt==48 && strstr(view[0],"Too many devices"),"monitor rejects 49th slot");
    /* Public attach API accepts up to 79-byte destinations even though the
       monitor input buffer itself is shorter than this complete command. */
    memset(filename,'x',sizeof(filename)-1); filename[79]=0;
    snprintf(text,sizeof(text),"p46 >5C0 14 %s",filename);
    memset(view,0,sizeof(view)); attachdev(text);
    ck(devcnt==48 && devices[47].fd!=DEV_NULL,"maximum destination installed at last slot");
    ck(!strcmp(devices[47].file,filename),"full destination retained, not shortened on disk");
    memset(view,0,sizeof(view)); memset(view[49],0x5a,sizeof(view[49]));
    strcpy(input,"a");
    ck(docommand(TRUE)==NULL_ACTION,"listing stays in monitor");
    ck(!strncmp(view[48],"LP46",4),"long last-slot row retains device identity");
    ck(memchr(view[48],0,sizeof(view[48]))!=NULL,"long listing row is terminated within its bounds");
    unsigned intact=1;
    for (unsigned n=0;n<sizeof(view[49]);n++) if ((unsigned char)view[49][n]!=0x5a) intact=0;
    ck(intact,"listing cannot overwrite following panel row");
    ck(!strcmp(devices[47].file,filename),"display truncation never changes attachment path");
    fclose(devices[47].fd); devices[47].fd=DEV_NULL;
    ck(unlink(filename)==0,"test-owned destination removed");
    printf("{\"checks\":%u,\"failures\":%u,\"monitor_commands_tested\":true,\"guest_booted\":false}\n",checks,failures);
    return failures?1:0;
}
