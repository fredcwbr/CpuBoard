/* Actual monitor read_line regression: other endpoints must not issue commands.
 * Includes maintained monitor source to exercise its private command reader.
 * No guest execution, console device or external service is used.
 */
#include "../src/tms99000_mon.c"
#include <assert.h>

static const unsigned char *wire;
static size_t wire_len, wire_pos, reset_at;
static bool pause_rx;
static ti990_mux_t transport;
static int source(void *ctx) {
    (void)ctx;
    if (pause_rx) { pause_rx=false; return -1; }
    if (wire_pos==reset_at) {
        reset_at=(size_t)-1;
        ti990_mux_transport_reset(&transport);
        return -1;
    }
    if (wire_pos>=wire_len) return -1;
    pause_rx=true;
    return wire[wire_pos++];
}
static void prepare(const unsigned char *bytes,size_t size,size_t boundary) {
    wire=bytes;wire_len=size;wire_pos=0;reset_at=boundary;pause_rx=false;
    ti990_mux_init(&transport,NULL,source,NULL);
    tms99000_mon_attach_mux(&transport);
}
int main(void) {
    char line[128];
    static const unsigned char first[]="\x1d_reset\n\x1d" "0mem\n";
    prepare(first,sizeof(first)-1,(size_t)-1);
    assert(read_line(line,sizeof(line)) && strcmp(line,"mem")==0);
    assert(ti990_mux_receive(&transport,47)=='r');
    static const unsigned char second[]="d 1\x1d_evil\n\x1d" "0mem\n";
    prepare(second,sizeof(second)-1,3);
    assert(read_line(line,sizeof(line)) && strcmp(line,"mem")==0);
    assert(transport.link_epoch==1);
    assert(ti990_mux_receive(&transport,47)=='e');
    tms99000_mon_attach_mux(NULL);
    puts("W2 REAL MONITOR: 5 assertions passed (panel authority and reconnect line reset)");
    return 0;
}
