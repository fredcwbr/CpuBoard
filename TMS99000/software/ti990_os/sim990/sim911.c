/***********************************************************************
*
* sim911.c - 911 VDT processing for the TI 990 Simulator.
*
* Changes:
*   11/06/03   DGP   Original.
*   11/17/03   DGP   Added escape sequence processing.
*   04/13/05   DGP   Added Backspace, PgUp and PgDn processing.
*                    Added Upcase keys switch.
*   04/14/05   DGP   Eat bare ESCAPE.
*   12/28/26   W1    Per-slot pthread mutex synchronization, active-VDT
*                    replacement/shutdown joined teardown (v911stop),
*                    SO_REUSEADDR & FD-leak fix, disconnect-safe escape
*                    parser, and cursorpos bounds clamping.
*
***********************************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <memory.h>
#include <ctype.h>
#include <errno.h>

#if defined (_WIN32)
#define __TTYROUTINES 0
#include <conio.h>
#include <windows.h>
#include <signal.h>
#include <process.h>
#include <winsock.h>
#define IAC 255
#define WILL 251
#define TELOPT_SGA 3
#define TELOPT_ECHO 1
#endif

#if defined(UNIX)
#include <unistd.h>
#include <sys/time.h>
#include <netdb.h>
#include <sys/types.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <arpa/telnet.h>
#include <pthread.h>
#endif

#include "simdef.h"

#define DEPTH 1
#define ESCAPE     0x1B
#define BACKSPACE  0x08

extern uint16 pcreg;	/* The program PC */
extern uint16 statreg;	/* The program status register */
extern uint16 wpreg;	/* The program Workspace Pointer */
extern uint16 lights;	/* The panel lights */

extern int run;
extern int idle;
extern int fault;
extern int devcnt;
extern int model;
extern int mapenabled;
extern int pancount;
extern char view[MAXVIEW][81];

extern Device devices[MAXDEVICES];

/*
 * Internal per-slot worker & synchronization state.
 * Kept outside Device so memset(devices, 0, ...) cannot corrupt live mutexes
 * or lose joinable thread handles, while preserving Device ABI unchanged.
 */
typedef struct
{
#if defined(UNIX)
   pthread_mutex_t lock;
   pthread_t thread;
#endif
   int running;
   int stop_requested;
   int listen_fd;
   int client_fd;
   unsigned long generation;
} V911Worker;

#if defined(UNIX)
static pthread_mutex_t v911_table_lock = PTHREAD_MUTEX_INITIALIZER;
static V911Worker v911_workers[MAXDEVICES];
static V911Worker v911_fallback_worker = {
   PTHREAD_MUTEX_INITIALIZER, 0, 0, 0, -1, -1, 0
};
static int v911_workers_inited = 0;

static V911Worker *
v911_worker_for (Device *dev)
{
   pthread_mutex_lock (&v911_table_lock);
   if (!v911_workers_inited)
   {
      int i;
      for (i = 0; i < MAXDEVICES; i++)
      {
         pthread_mutex_init (&v911_workers[i].lock, NULL);
         v911_workers[i].running = 0;
         v911_workers[i].stop_requested = 0;
         v911_workers[i].listen_fd = -1;
         v911_workers[i].client_fd = -1;
         v911_workers[i].generation = 0;
      }
      v911_workers_inited = 1;
   }
   pthread_mutex_unlock (&v911_table_lock);

   if (dev >= &devices[0] && dev < &devices[MAXDEVICES])
   {
      return &v911_workers[dev - &devices[0]];
   }
   return &v911_fallback_worker;
}

static inline void v911_lock (V911Worker *w)   { pthread_mutex_lock (&w->lock); }
static inline void v911_unlock (V911Worker *w) { pthread_mutex_unlock (&w->lock); }
#else
static V911Worker v911_workers[MAXDEVICES];
static V911Worker v911_fallback_worker = { 0, 0, -1, -1, 0 };
static V911Worker *v911_worker_for (Device *dev)
{
   if (dev >= &devices[0] && dev < &devices[MAXDEVICES])
      return &v911_workers[dev - &devices[0]];
   return &v911_fallback_worker;
}
static inline void v911_lock (V911Worker *w)   { (void)w; }
static inline void v911_unlock (V911Worker *w) { (void)w; }
#endif

static int
v911_clamp_cursor (int pos)
{
   if (pos < 0) return 0;
   if (pos >= V911SCREENSIZE) return V911SCREENSIZE - 1;
   return pos;
}

static int
v911_should_stop (V911Worker *w)
{
   int stop;
   v911_lock (w);
   stop = w->stop_requested;
   v911_unlock (w);
   return stop;
}

/***********************************************************************
* Nwrite - Network write.
***********************************************************************/

static int
Nwrite (int fd,
	const void *buf,
	int count)
{
   int cnt;

   cnt = send (fd, buf, count, 0);
#ifdef DEBUG911TASK
   if (cnt < 0) PERROR ("Nwrite");
#endif
   return (cnt);
}

/***********************************************************************
* Nread - Network read.
***********************************************************************/

static int
Nread (int fd,
       uint8 *buf,
       int count)
{
   int cnt;

   cnt = recv (fd, buf, count, 0);
#ifdef DEBUG911TASK
   if (cnt < 0) PERROR ("Nread");
#endif
   return (cnt);
}

/***********************************************************************
* v911doiac - VDT 911 IAC processor. We just eat them.
***********************************************************************/

static int
v911doiac (int fd)
{
   uint8 buf[2];

#ifdef DEBUG911TASK
   fprintf (stderr, "v911doiac: entered\n");
#endif
   if (Nread (fd, buf, 1) != 1) return -1;
#ifdef DEBUG911TASK
   fprintf (stderr, "   c1 = %02X\n", buf[0]);
#endif
   if (Nread (fd, buf, 1) != 1) return -1;
#ifdef DEBUG911TASK
   fprintf (stderr, "   c2 = %02X\n", buf[0]);
#endif
   return 0;
}

static int
v911_drain_tilde (int fd, uint8 *buf)
{
   while (buf[0] != '~')
   {
      if (Nread (fd, buf, 1) != 1) return -1;
#ifdef DEBUG911ESCAPE
      fprintf (stderr, "   cx = %02X(%c)\n", buf[0], buf[0]);
#endif
   }
   return 0;
}

/***********************************************************************
* v911escape - VDT 911 escape processor.
***********************************************************************/

static uint8
v911escape (int fd, int *eof_out)
{
   uint8 retchar = 0;
   uint8 buf[2];

   if (eof_out) *eof_out = 0;
#ifdef DEBUG911ESCAPE
   fprintf (stderr, "v911escape: entered\n");
#endif
   if (Nread (fd, buf, 1) != 1)
   {
      if (eof_out) *eof_out = 1;
      return 0;
   }
#ifdef DEBUG911ESCAPE
   fprintf (stderr, "   c1 = %02X(%c)\n", buf[0], buf[0]);
#endif
   switch (buf[0])
   {
   case 'O':
      if (Nread (fd, buf, 1) != 1) { if (eof_out) *eof_out = 1; return 0; }
#ifdef DEBUG911ESCAPE
      fprintf (stderr, "   c2 = %02X(%c)\n", buf[0], buf[0]);
#endif
      switch (buf[0])
      {
      case 'P': retchar = 0x92; break; /* F1 */
      case 'Q': retchar = 0x93; break; /* F2 */
      case 'R': retchar = 0x94; break; /* F3 */
      case 'S': retchar = 0x95; break; /* F4 */
      default: ;
      }
      break;

   case '[':
      if (Nread (fd, buf, 1) != 1) { if (eof_out) *eof_out = 1; return 0; }
#ifdef DEBUG911ESCAPE
      fprintf (stderr, "   c2 = %02X(%c)\n", buf[0], buf[0]);
#endif
      switch (buf[0])
      {
      case 'A': retchar = 0x89; break; /* Up arrow */
      case 'B': retchar = 0x8B; break; /* Down arrow */
      case 'C': retchar = 0x8A; break; /* Right arrow */
      case 'D': retchar = 0x88; break; /* Left arrow */
      case '1':
         if (Nread (fd, buf, 1) != 1) { if (eof_out) *eof_out = 1; return 0; }
         switch (buf[0])
         {
         case '5': retchar = 0x96; break; /* F5 */
         case '7': retchar = 0x97; break; /* F6 */
         case '8': retchar = 0x98; break; /* F7 */
         case '9': retchar = 0x99; break; /* F8 */
         case '~': retchar = 0x82; break; /* HOME */
         default: ;
         }
         if (v911_drain_tilde (fd, buf) < 0) { if (eof_out) *eof_out = 1; return 0; }
         break;

      case '2':
         if (Nread (fd, buf, 1) != 1) { if (eof_out) *eof_out = 1; return 0; }
         switch (buf[0])
         {
         case '0': retchar = 0x9B; break; /* F9  - CMD */
         case '1': retchar = 0x9C; break; /* F10 - GOLD */
         case '3': retchar = 0x80; break; /* F11 - ERASE FIELD */
         case '4': retchar = 0x81; break; /* F12 - ERASE INPUT */
         case '~': retchar = 0x86; break; /* INSERT */
         default: ;
         }
         if (v911_drain_tilde (fd, buf) < 0) { if (eof_out) *eof_out = 1; return 0; }
         break;

      case '3':
         if (Nread (fd, buf, 1) != 1) { if (eof_out) *eof_out = 1; return 0; }
         if (buf[0] == '~') retchar = 0x84; /* DELETE */
         if (v911_drain_tilde (fd, buf) < 0) { if (eof_out) *eof_out = 1; return 0; }
         break;

      case '5': /* PgUp - F2 */
         retchar = 0x93;
         if (v911_drain_tilde (fd, buf) < 0) { if (eof_out) *eof_out = 1; return 0; }
         break;

      case '6': /* PgDn - F1 */
         retchar = 0x92;
         if (v911_drain_tilde (fd, buf) < 0) { if (eof_out) *eof_out = 1; return 0; }
         break;

      default:
         if (v911_drain_tilde (fd, buf) < 0) { if (eof_out) *eof_out = 1; return 0; }
         break;
      }
      break;

   default:
      return (0);
   }

#ifdef DEBUG911ESCAPE
   fprintf (stderr, "   retchar = %02X\n", retchar);
#endif
   return (retchar);
}

/***********************************************************************
* v911task - VDT 911 connection task
***********************************************************************/

static void *
v911task (void *vdev)
{
   Device *dev = (Device *)vdev;
   V911Worker *w = v911_worker_for (dev);
   int sfd;
   int fd;
   int maxfd;
   int i;
   socklen_t fromlen;
   int row, col;
   int unit_num;
   char dev_name[80];
   char file_label[80];
   char screen_snap[V911SCREENSIZE];
   struct timeval tv;
   struct sockaddr_in peer;
   struct sockaddr_in frominet;
   fd_set readfds;
   char msg[256];
   uint8 buf[2];
   uint8 will_sga[3]  = { IAC, WILL, TELOPT_SGA };
   uint8 will_echo[3] = { IAC, WILL, TELOPT_ECHO };

   v911_lock (w);
   sfd = w->listen_fd;
   unit_num = dev->unit;
   snprintf (dev_name, sizeof (dev_name), "%s", dev->dev);
   v911_unlock (w);

   while (!v911_should_stop (w))
   {
#ifdef DEBUG911TASK
      fprintf (stderr, "v911task: starting: dev = %s, sfd = %d\n", dev_name, sfd);
#endif
      v911_lock (w);
      snprintf (dev->file, sizeof (dev->file), "%d", unit_num);
      v911_unlock (w);

      /* Poll listening socket with short timeout so v911stop wakes promptly */
      if (sfd < 0) break;
      FD_ZERO (&readfds);
      FD_SET (sfd, &readfds);
      tv.tv_sec = 0;
      tv.tv_usec = 10000;
      maxfd = select (sfd + 1, &readfds, NULL, NULL, &tv);
      if (maxfd < 0)
      {
         if (ERRNO == EINTR || ERRNO == EAGAIN) continue;
         break;
      }
      if (maxfd == 0) continue;
      if (v911_should_stop (w)) break;

      fromlen = (socklen_t)sizeof (struct sockaddr_in);
      if ((fd = accept (sfd,
                        (struct sockaddr *)&frominet,
                        &fromlen)) < 0)
      {
         if (v911_should_stop (w)) break;
         if (ERRNO == EAGAIN || ERRNO == EINTR) continue;
         break;
      }

      v911_lock (w);
      if (w->stop_requested)
      {
         v911_unlock (w);
         CLOSE (fd);
         break;
      }
      w->client_fd = fd;
      v911_unlock (w);

      fromlen = (socklen_t)sizeof (peer);
      if (getpeername (fd, (struct sockaddr *)&peer, &fromlen) < 0)
      {
         v911_lock (w);
         w->client_fd = -1;
         v911_unlock (w);
         CLOSE (fd);
         continue;
      }
      {
         char ipbuf[64];
         if (!inet_ntop (AF_INET, &peer.sin_addr, ipbuf, sizeof (ipbuf)))
            snprintf (ipbuf, sizeof (ipbuf), "peer");
         snprintf (file_label, sizeof (file_label), "%s:%d", ipbuf, unit_num);
         v911_lock (w);
         snprintf (dev->file, sizeof (dev->file), "%s", file_label);
         dev->info.vdtinfo.cursorpos = 1840;
         v911_unlock (w);
      }

      /* Tell the telnet client we're doing the work */
      if (Nwrite (fd, will_sga, 3) < 0 || Nwrite (fd, will_echo, 3) < 0)
      {
         goto CLIENT_CLOSE;
      }

      /* Display introduction banner */
      snprintf (msg, sizeof (msg), "%c[2J%c[1;1Hsim990 %s VDT911 %s on %s",
                ESCAPE, ESCAPE, VERSION, dev_name, file_label);
      if (Nwrite (fd, msg, (int)strlen (msg)) < 0)
      {
         goto CLIENT_CLOSE;
      }

      /* Process connection */
      while (!v911_should_stop (w))
      {
         int do_redraw = 0;
         int curpos = 0;

         v911_lock (w);
         if (dev->cbreak)
         {
            dev->cbreak = FALSE;
            do_redraw = 1;
            memcpy (screen_snap, dev->info.vdtinfo.screen, V911SCREENSIZE);
         }
         curpos = v911_clamp_cursor (dev->info.vdtinfo.cursorpos);
         v911_unlock (w);

         if (do_redraw)
         {
            snprintf (msg, sizeof (msg), "%c[2J%c[1;1H", ESCAPE, ESCAPE);
            if (Nwrite (fd, msg, (int)strlen (msg)) < 0) break;
            for (i = 0; i < 24; i++)
            {
               if (Nwrite (fd, &screen_snap[i * 80], 80) < 0) break;
            }
            if (i < 24) break;
         }

         row = (curpos / 80) + 1;
         col = (curpos % 80) + 1;
         snprintf (msg, sizeof (msg), "%c[%d;%dH", ESCAPE, row, col);
         if (Nwrite (fd, msg, (int)strlen (msg)) < 0) break;

         FD_ZERO (&readfds);
         FD_SET (fd, &readfds);
         tv.tv_sec = 0;
         tv.tv_usec = 10000;
         maxfd = select (fd + 1, &readfds, NULL, NULL, &tv);
         if (maxfd < 0)
         {
            if (ERRNO != EINTR && ERRNO != EAGAIN) break;
            continue;
         }
         if (maxfd == 0) continue;
         if (v911_should_stop (w)) break;

         if (Nread (fd, buf, 1) == 1)
         {
            if (buf[0] == IAC)
            {
               if (v911doiac (fd) < 0) break;
            }
            else if (buf[0] == ESCAPE)
            {
               int eof_flag = 0;
               uint8 c = v911escape (fd, &eof_flag);
               if (eof_flag) break;
               if (c != 0)
               {
                  v911_lock (w);
                  dev->inchar = c;
                  dev->info.vdtinfo.kbchar = TRUE;
                  if (dev->intenabled)
                     dev->info.vdtinfo.kbint = TRUE;
                  v911_unlock (w);
               }
            }
            else if (buf[0] > 0 && buf[0] < 0x7F)
            {
               uint8 ch = buf[0];
               v911_lock (w);
               if (dev->info.vdtinfo.upcasekeys && islower (ch))
                  ch = (uint8)toupper (ch);
               if (ch == BACKSPACE) ch = 0x88;
               dev->inchar = ch;
               dev->info.vdtinfo.kbchar = TRUE;
               if (dev->intenabled)
                  dev->info.vdtinfo.kbint = TRUE;
               v911_unlock (w);
            }
         }
         else
         {
            break;
         }
      }

CLIENT_CLOSE:
      v911_lock (w);
      w->client_fd = -1;
      dev->cbreak = TRUE;
      v911_unlock (w);
      CLOSE (fd);
   }

   return NULL;
}

/***********************************************************************
* v911stop - Stop and join worker thread, then close sockets safely
***********************************************************************/

void
v911stop (Device *dev)
{
   V911Worker *w;
   int lfd = -1;
   int cfd = -1;
   int was_running = 0;
#if defined(UNIX)
   pthread_t th = 0;
#endif

   if (!dev) return;
   w = v911_worker_for (dev);

   v911_lock (w);
   w->stop_requested = 1;
   lfd = w->listen_fd;
   if (lfd < 0 && dev->info.vdtinfo.sfd >= 0) lfd = dev->info.vdtinfo.sfd;
   cfd = w->client_fd;
   was_running = w->running;
#if defined(UNIX)
   th = w->thread;
#endif
   v911_unlock (w);

#if defined(UNIX)
   if (cfd >= 0) (void)shutdown (cfd, SHUT_RDWR);
   if (lfd >= 0) (void)shutdown (lfd, SHUT_RDWR);
   if (was_running)
   {
      (void)pthread_join (th, NULL);
   }
#endif

   v911_lock (w);
   w->running = 0;
   w->stop_requested = 0;
   w->client_fd = -1;
   if (w->listen_fd >= 0)
   {
      CLOSE (w->listen_fd);
      w->listen_fd = -1;
   }
   else if (dev->info.vdtinfo.sfd >= 0)
   {
      CLOSE (dev->info.vdtinfo.sfd);
   }
   dev->info.vdtinfo.sfd = -1;
   dev->info.vdtinfo.kbchar = FALSE;
   dev->info.vdtinfo.kbint = FALSE;
   v911_unlock (w);
}

/***********************************************************************
* v911poll_kbint - Thread-safe check-and-clear of pending keyboard IRQ
***********************************************************************/

int
v911poll_kbint (Device *dev)
{
   V911Worker *w;
   int pending = 0;

   if (!dev) return 0;
   w = v911_worker_for (dev);
   v911_lock (w);
   if (dev->info.vdtinfo.kbint)
   {
      dev->info.vdtinfo.kbint = FALSE;
      pending = 1;
   }
   v911_unlock (w);
   return pending;
}

/***********************************************************************
* v911start - Start connection task (stopping any prior worker cleanly)
***********************************************************************/

void
v911start (Device *dev)
{
   V911Worker *w;
   int new_sfd;
   int rc = 0;

   if (!dev) return;
   w = v911_worker_for (dev);
   new_sfd = dev->info.vdtinfo.sfd;

   /* If an old worker is somehow still running on this slot, join it first */
   v911_lock (w);
   if (w->running)
   {
      v911_unlock (w);
      v911stop (dev);
      v911_lock (w);
   }
   memset (dev->info.vdtinfo.screen, ' ', V911SCREENSIZE);
   dev->info.vdtinfo.kbchar = FALSE;
   dev->info.vdtinfo.kbint = FALSE;
   dev->info.vdtinfo.cursorpos = 0;
   dev->info.vdtinfo.sfd = new_sfd;
   w->listen_fd = new_sfd;
   w->client_fd = -1;
   w->stop_requested = 0;
   w->generation++;

#if defined(UNIX)
   rc = pthread_create (&w->thread, NULL, v911task, (void *)dev);
   if (rc == 0)
   {
      w->running = 1;
   }
#elif defined(_WIN32)
   if (_beginthread ((void (*)(void *))v911task, 0, (void *)dev) == (uintptr_t)-1)
      rc = -1;
   else
      w->running = 1;
#endif
   v911_unlock (w);

   if (rc != 0)
   {
      snprintf (view[0], sizeof (view[0]), "v911start: thread create failed: %s",
                strerror (rc > 0 ? rc : ERRNO));
#ifdef DEBUG911TASK
      fprintf (stderr, "%s\n", view[0]);
#endif
   }
}

/***********************************************************************
* v911open - Open a connection for the 911
***********************************************************************/

FILE *
v911open (char *bp, char *mode, int *pfd)
{
   int sfd;
   int port;
   int opt = 1;
   struct sockaddr_in sinme;
#if defined(_WIN32)
   WSADATA nt_data;
#endif
   (void)mode;

#ifdef DEBUG911TASK
   fprintf (stderr, "v911open: bp = %s\n", bp);
#endif

   memset (&sinme, 0, sizeof (sinme));

#if defined(_WIN32)
   if (WSAStartup (MAKEWORD (1, 1), &nt_data) != 0)
   {
      snprintf (view[0], sizeof (view[0]), "v911open: WSAStartup failed: %s",
                strerror (ERRNO));
      snprintf (view[1], sizeof (view[1]), "socket: %.60s", bp);
      return (NULL);
   }
#endif

   port = atoi (bp);
   sinme.sin_port = htons ((uint16_t)port);
   sinme.sin_family = AF_INET;
   sinme.sin_addr.s_addr = htonl (INADDR_ANY);

   if ((sfd = socket (AF_INET, SOCK_STREAM, 0)) < 0)
   {
      snprintf (view[0], sizeof (view[0]), "v911open: socket failed: %s",
                strerror (ERRNO));
      snprintf (view[1], sizeof (view[1]), "socket: %.60s", bp);
      return (NULL);
   }

   (void)setsockopt (sfd, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof (opt));

   if (bind (sfd, (struct sockaddr *)&sinme, sizeof (sinme)) < 0)
   {
      snprintf (view[0], sizeof (view[0]), "v911open: bind failed: %s",
                strerror (ERRNO));
      snprintf (view[1], sizeof (view[1]), "socket: %.60s", bp);
      CLOSE (sfd);
      return (NULL);
   }

   if (listen (sfd, DEPTH) < 0)
   {
      snprintf (view[0], sizeof (view[0]), "v911open: listen failed: %s",
                strerror (ERRNO));
      snprintf (view[1], sizeof (view[1]), "socket: %.60s", bp);
      CLOSE (sfd);
      return (NULL);
   }

   *pfd = sfd;
   return (DEV_VDT);
}

/***********************************************************************
* v911seto - Set CRU bit to one.
***********************************************************************/

void
v911seto (Device *dev, uint8 disp)
{
   V911Worker *w = v911_worker_for (dev);
   int fire_irq = 0;
   int16 irq_lvl = 0;

#ifdef DEBUG911CRU
   fprintf (stderr, "CRU %04X SBO %d\n", R12, disp);
#endif

   if (dev->cdevaddr == R12)
   {
      disp += 8;
   }

   v911_lock (w);
   if (dev->info.vdtinfo.wrdsel == 0)
   {
      switch (disp)
      {
      case 7: /* Hi/Lo intensity select */
         break;

      case 8: /* Write data strobe */
         dev->info.vdtinfo.screen[v911_clamp_cursor (dev->info.vdtinfo.cursorpos)] =
            (char)dev->outchar;
         dev->cbreak = TRUE;
         break;

      case 9: /* Test mode */
         break;

      case 10: /* Cursor Move */
         dev->info.vdtinfo.cursorpos--;
         if (dev->info.vdtinfo.cursorpos < 0)
            dev->info.vdtinfo.cursorpos = V911SCREENSIZE - 1;
         break;

      case 11: /* Blinking cursor enable */
         break;

      case 12: /* Keyboard interrupt enable */
         dev->intenabled = TRUE;
         if (dev->info.vdtinfo.kbchar)
         {
            fire_irq = 1;
            irq_lvl = dev->intlvl;
         }
         break;

      case 13: /* Hi/Lo intensity enable */
         break;

      case 14: /* Display Enable */
         break;

      case 15: /* Word select */
         dev->info.vdtinfo.oldsel = dev->info.vdtinfo.wrdsel;
         dev->info.vdtinfo.wrdsel = 1;
         break;

      default: ;
      }
   }
   else
   {
      switch (disp)
      {
      case 12: /* Display cursor */
         break;

      case 13: /* Keyboard ack */
         break;

      case 14: /* Beep enable strobe */
         break;

      case 15: /* Word select */
         dev->info.vdtinfo.oldsel = dev->info.vdtinfo.wrdsel;
         dev->info.vdtinfo.wrdsel = 1;
         break;

      default: ;
      }
   }
   v911_unlock (w);

   if (fire_irq) geninterrupt (irq_lvl);
}

/***********************************************************************
* v911setz - Set CRU bit to zero.
***********************************************************************/

void
v911setz (Device *dev, uint8 disp)
{
   V911Worker *w = v911_worker_for (dev);

#ifdef DEBUG911CRU
   fprintf (stderr, "CRU %04X SBZ %d\n", R12, disp);
#endif

   if (dev->cdevaddr == R12)
   {
      disp += 8;
   }

   v911_lock (w);
   if (dev->info.vdtinfo.wrdsel == 0)
   {
      switch (disp)
      {
      case 7: /* Hi/Lo intensity select */
         break;

      case 8: /* Write data strobe */
         dev->info.vdtinfo.screen[v911_clamp_cursor (dev->info.vdtinfo.cursorpos)] =
            (char)dev->outchar;
         dev->cbreak = TRUE;
         break;

      case 9: /* Test mode */
         break;

      case 10: /* Cursor Move */
         dev->info.vdtinfo.cursorpos++;
         if (dev->info.vdtinfo.cursorpos >= V911SCREENSIZE)
            dev->info.vdtinfo.cursorpos = 0;
         break;

      case 11: /* Blinking cursor enable */
         break;

      case 12: /* Keyboard interrupt enable */
         dev->intenabled = FALSE;
         break;

      case 13: /* Hi/Lo intensity enable */
         break;

      case 14: /* Display Enable */
         break;

      case 15: /* Word select */
         dev->info.vdtinfo.oldsel = dev->info.vdtinfo.wrdsel;
         dev->info.vdtinfo.wrdsel = 0;
         break;

      default: ;
      }
   }
   else
   {
      switch (disp)
      {
      case 12: /* Display cursor */
         break;

      case 13: /* Keyboard ack */
         break;

      case 14: /* Beep enable strobe */
         break;

      case 15: /* Word select  */
         dev->info.vdtinfo.oldsel = dev->info.vdtinfo.wrdsel;
         dev->info.vdtinfo.wrdsel = 0;
         break;

      default: ;
      }
   }
   v911_unlock (w);
}

/***********************************************************************
* v911tb - Test CRU bit.
***********************************************************************/

void
v911tb (Device *dev, uint8 disp)
{
   /* Preserve the legacy base/control-alias interface for existing callers. */
   if (dev->cdevaddr == R12) disp += 8;
   v911tb_bit (dev, disp);
}

/* Canonical 0..15 device-relative bit; independent of the guest's R12 alias. */
void
v911tb_bit (Device *dev, uint8 disp)
{
   V911Worker *w = v911_worker_for (dev);
   int set_eq = 0;
   int fire_irq = 0;
   int16 irq_lvl = 0;

#ifdef DEBUG911CRU
   fprintf (stderr, "CRU %04X TB bit %d", R12, disp);
#endif

   CLR_EQ;
   v911_lock (w);
   if (dev->info.vdtinfo.wrdsel == 0)
   {
      switch (disp)
      {
      case 7: /* Low intensity */
         break;

      case 15: /* Keyboard ready */
         if (dev->info.vdtinfo.kbchar)
         {
            dev->info.vdtinfo.kbchar = FALSE;
            set_eq = 1;
            if (dev->intenabled)
            {
               fire_irq = 1;
               irq_lvl = dev->intlvl;
            }
         }
         break;

      default: ;
      }
   }
   else
   {
      switch (disp)
      {
      case 10: /* Cursor MSB */
         if (dev->info.vdtinfo.cursorpos & 0x400) set_eq = 1;
         break;

      case 11: /* Keyboard MSB */
         if (dev->inchar & 0x80) set_eq = 1;
         break;

      case 12: /* Terminal ready */
         break;

      case 13: /* Previous state */
         if (dev->info.vdtinfo.oldsel == 1) set_eq = 1;
         break;

      case 14: /* Keyboard parity error */
         break;

      case 15: /* Keyboard ready */
         if (dev->info.vdtinfo.kbchar)
         {
            dev->info.vdtinfo.kbchar = FALSE;
            set_eq = 1;
         }
         break;

      default: ;
      }
   }
   v911_unlock (w);

   if (set_eq) SET_EQ;
   if (fire_irq) geninterrupt (irq_lvl);
#ifdef DEBUG911CRU
   if (set_eq) fprintf (stderr, " TRUE");
   fprintf (stderr, "\n");
#endif
}

/***********************************************************************
* v911ldcr - Load CRU.
***********************************************************************/

void
v911ldcr (Device *dev, uint16 cnt, uint16 dat)
{
   V911Worker *w = v911_worker_for (dev);
   (void)cnt;

#ifdef DEBUG911CRU
   fprintf (stderr, "CRU %04X LDCR CNT %d DAT %02X", R12, cnt, dat);
#endif

   v911_lock (w);
   if (dev->info.vdtinfo.wrdsel == 0)
   {
      dat &= 0x7F;
      if (dat < ' ' || dat > 0x7E) dat = ' ';
      dev->outchar = dat;
   }
   else
   {
      if (dat >= V911SCREENSIZE) dat = V911SCREENSIZE - 1;
      dev->info.vdtinfo.cursorpos = dat;
   }
   v911_unlock (w);
#ifdef DEBUG911CRU
   fprintf (stderr, "\n");
#endif
}

/***********************************************************************
* v911stcr - Store CRU.
***********************************************************************/

uint16
v911stcr (Device *dev, uint16 cnt)
{
   V911Worker *w = v911_worker_for (dev);
   uint16 dat = 0;

   v911_lock (w);
   if (dev->info.vdtinfo.wrdsel == 0)
   {
      int mask = (cnt == 7) ? 0x7F : 0xFF;
      int curpos = v911_clamp_cursor (dev->info.vdtinfo.cursorpos);

      if (R12 == dev->devaddr)
      {
         if (cnt > 8)
            dat = (uint16)((dev->inchar << 8) |
                           ((uint8)dev->info.vdtinfo.screen[curpos]));
         else
            dat = (uint8)dev->info.vdtinfo.screen[curpos];
      }
      else
      {
         dat = (uint16)(dev->inchar & mask);
      }
   }
   else
   {
      dat = (uint16)v911_clamp_cursor (dev->info.vdtinfo.cursorpos);
   }
   v911_unlock (w);

#ifdef DEBUG911CRU
   fprintf (stderr, "CRU %04X STCR CNT %d DAT %02X\n", R12, cnt, dat);
#endif
   return (dat);
}
