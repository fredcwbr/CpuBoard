/*
 * Bounded host-side W1 sim911 pthread lifecycle, synchronization, active-VDT
 * replacement, disconnect safety, and joined-teardown verification suite.
 *
 * Uses ephemeral loopback TCP sockets (port 0 -> OS-assigned port) so no
 * fixed ports or live services are touched. Safe under ASan/UBSan and TSan.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <pthread.h>

#include "simdef.h"

/* Minimal simulator globals required to link sim911.c standalone */
uint16 pcreg = 0, statreg = 0, wpreg = 0, lights = 0;
uint8  memory[MEMSIZE];
int    run = 0, idle = 0, fault = 0, devcnt = 0, model = 10;
int    mapenabled = 0, pancount = 0;
char   view[MAXVIEW][81];
Device devices[MAXDEVICES];

static pthread_mutex_t g_irq_lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned g_irq_count = 0;
static int g_last_irq_lvl = -1;
static uint16 g_regs[16];

uint16 getreg (uint16 reg) { return g_regs[reg & 15u]; }
void   putreg (uint16 reg, uint16 val) { g_regs[reg & 15u] = val; }

int geninterrupt (uint16 level)
{
   pthread_mutex_lock (&g_irq_lock);
   g_irq_count++;
   g_last_irq_lvl = (int)level;
   pthread_mutex_unlock (&g_irq_lock);
   return 0;
}

static unsigned g_checks = 0, g_failures = 0;
#define CHECK(cond, msg) do { \
   g_checks++; \
   if (!(cond)) { \
      fprintf (stderr, "FAIL [%s:%d]: %s\n", __FILE__, __LINE__, (msg)); \
      g_failures++; \
   } \
} while (0)

static int get_bound_port (int sfd)
{
   struct sockaddr_in sa;
   socklen_t len = sizeof (sa);
   if (getsockname (sfd, (struct sockaddr *)&sa, &len) < 0) return -1;
   return (int)ntohs (sa.sin_port);
}

static int connect_loopback (int port)
{
   int fd = socket (AF_INET, SOCK_STREAM, 0);
   if (fd < 0) return -1;
   struct sockaddr_in sa;
   memset (&sa, 0, sizeof (sa));
   sa.sin_family = AF_INET;
   sa.sin_port = htons ((uint16_t)port);
   sa.sin_addr.s_addr = htonl (INADDR_LOOPBACK);
   if (connect (fd, (struct sockaddr *)&sa, sizeof (sa)) < 0)
   {
      close (fd);
      return -1;
   }
   return fd;
}

static void drain_nonblock (int fd)
{
   char tmp[256];
   struct timeval tv = { 0, 20000 };
   fd_set rfds;
   for (int k = 0; k < 4; k++)
   {
      FD_ZERO (&rfds);
      FD_SET (fd, &rfds);
      if (select (fd + 1, &rfds, NULL, NULL, &tv) <= 0) break;
      if (recv (fd, tmp, sizeof (tmp), 0) <= 0) break;
   }
}

int main (void)
{
   memset (devices, 0, sizeof (devices));
   memset (memory, 0, sizeof (memory));
   devcnt = 1;

   /* 1. Open ephemeral V911 listener, start worker, verify clean stop/join while idle */
   int sfd = -1;
   FILE *f = v911open ("0", "r+", &sfd);
   CHECK (f == DEV_VDT && sfd >= 0, "v911open ephemeral port succeeds");
   int port1 = get_bound_port (sfd);
   CHECK (port1 > 0, "ephemeral listening port assigned");

   Device *d = &devices[0];
   d->fd = f;
   d->type = VDT911;
   d->unit = port1;
   d->devaddr = 0x0100;
   d->cdevaddr = 0x0110;
   d->intlvl = 10;
   d->intenabled = TRUE;
   strcpy (d->dev, "VDT0");
   d->info.vdtinfo.sfd = sfd;

   v911start (d);
   usleep (30000);
   v911stop (d);
   CHECK (d->info.vdtinfo.sfd == -1, "v911stop joined idle worker and closed listen socket");

   /* 2. Re-open on SAME port (verifies SO_REUSEADDR + no FD leak), connect active client,
         exchange concurrent CRU screen writes & keyboard input, then stop/replace while connected */
   char portstr[16];
   snprintf (portstr, sizeof (portstr), "%d", port1);
   sfd = -1;
   f = v911open (portstr, "r+", &sfd);
   CHECK (f == DEV_VDT && sfd >= 0, "re-open same port succeeds (SO_REUSEADDR)");
   d->fd = f;
   d->info.vdtinfo.sfd = sfd;
   d->intenabled = TRUE;
   v911start (d);

   int cfd = connect_loopback (port1);
   CHECK (cfd >= 0, "loopback client connected to active V911 worker");
   drain_nonblock (cfd);

   /* Concurrent screen writes & cursor motion from main thread while worker redraws */
   putreg (12, 0x0100);
   for (int i = 0; i < 64; i++)
   {
      v911ldcr (d, 8, (uint16)('A' + (i % 26)));
      v911seto (d, 8);  /* strobe char -> sets cbreak */
      v911setz (d, 10); /* advance cursor */
   }
   /* Also test cursor wrap at 0 and V911SCREENSIZE-1 (V911-BUG-6 bounds check) */
   v911seto (d, 15); /* wrdsel = 1 */
   v911ldcr (d, 11, 0);
   v911setz (d, 15); /* wrdsel = 0 */
   v911seto (d, 10); /* decrement from 0 -> must wrap to V911SCREENSIZE - 1 (2047) */
   v911seto (d, 15);
   uint16 wrapped = v911stcr (d, 11);
   CHECK (wrapped == V911SCREENSIZE - 1, "cursor wrap stays strictly inside [0, 2047]");
   v911setz (d, 15);

   /* Send a normal keystroke and verify thread-safe delivery & ordering */
   const uint8 key_z = 'z';
   CHECK (send (cfd, &key_z, 1, 0) == 1, "client sent keystroke");
   int got_irq = 0;
   for (int tries = 0; tries < 50; tries++)
   {
      if (v911poll_kbint (d)) { got_irq = 1; break; }
      usleep (5000);
   }
   CHECK (got_irq == 1, "v911poll_kbint observed synchronized keyboard IRQ");
   putreg (12, 0x0110);
   v911tb_bit (d, 15);
   CHECK ((statreg & 0x2000) != 0, "TB 15 reports keyboard ready");
   uint16 ch = v911stcr (d, 8);
   CHECK ((ch & 0x7F) == 'z', "inchar received cleanly before kbchar flag");

   /* Active-VDT replacement while client is still connected: must join cleanly without hang or race */
   v911stop (d);
   CHECK (d->info.vdtinfo.sfd == -1, "active connected worker joined cleanly on stop/replace");
   close (cfd);

   /* 3. Mid-escape disconnect test (V911-BUG-7: must not spin forever!) */
   sfd = -1;
   f = v911open ("0", "r+", &sfd);
   CHECK (f == DEV_VDT && sfd >= 0, "open second ephemeral V911");
   int port2 = get_bound_port (sfd);
   d->fd = f;
   d->unit = port2;
   d->info.vdtinfo.sfd = sfd;
   v911start (d);

   cfd = connect_loopback (port2);
   CHECK (cfd >= 0, "connected client for mid-escape disconnect test");
   const uint8 partial_esc[3] = { 0x1B, '[', '1' }; /* incomplete ESC [ 1 ... no '~' */
   CHECK (send (cfd, partial_esc, sizeof (partial_esc), 0) == 3, "sent truncated escape sequence");
   usleep (20000);
   close (cfd); /* disconnect mid-escape! */
   usleep (30000);
   v911stop (d); /* must return promptly without spinning! */
   CHECK (d->info.vdtinfo.sfd == -1, "worker survived mid-escape disconnect and joined cleanly");

   /* 4. Idempotent double-stop must not crash or double-close */
   v911stop (d);
   CHECK (d->info.vdtinfo.sfd == -1, "double v911stop is safe/idempotent");

   printf ("SIM911 PTHREAD LIFECYCLE SUITE: %u checks, %u failures\n", g_checks, g_failures);
   return g_failures ? 1 : 0;
}
