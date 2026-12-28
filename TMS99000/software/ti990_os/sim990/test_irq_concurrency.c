/* Real simio interrupt producer/acknowledger concurrency regression.
 * Synthetic requests only; no images, guest, clock thread or device activation.
 * Academia Co-scientist / Academia.edu, GPT-6.1 Sol; remote Linux test.
 * Dave Pitts and original sim990 contributors retain their notices.
 */
#include <stdio.h>
#include <stdlib.h>
#include <pthread.h>
#include "simio.c"

#define ROUNDS 10000
#define BURST 64
static pthread_barrier_t start_round, finish_round;
static void *producer(void *argument)
{
    unsigned level = *(unsigned *)argument;
    for (unsigned round = 0; round < ROUNDS; ++round) {
        pthread_barrier_wait(&start_round);
        for (unsigned i = 0; i < BURST; ++i) {
            clrinterrupt(level);
            geninterrupt(level);
        }
        pthread_barrier_wait(&finish_round);
    }
    return NULL;
}
int main(void)
{
    pthread_t threads[2];
    unsigned levels[2] = {5, 13}, failures = 0;
    intsenabled = TRUE;
    if (pthread_barrier_init(&start_round, NULL, 3) ||
        pthread_barrier_init(&finish_round, NULL, 3)) return 2;
    for (unsigned i = 0; i < 2; ++i)
        if (pthread_create(&threads[i], NULL, producer, &levels[i])) return 2;
    for (unsigned round = 0; round < ROUNDS; ++round) {
        intrequest = 0;
        pthread_barrier_wait(&start_round);
        pthread_barrier_wait(&finish_round);
        if (!chkinterrupt(5) || !chkinterrupt(13)) ++failures;
    }
    for (unsigned i = 0; i < 2; ++i) pthread_join(threads[i], NULL);
    pthread_barrier_destroy(&start_round);
    pthread_barrier_destroy(&finish_round);
    printf("IRQ concurrency: %u rounds, %u operations/producer/round; %u lost-request rounds\n",
           ROUNDS, 2u * BURST, failures);
    return failures ? 1 : 0;
}
