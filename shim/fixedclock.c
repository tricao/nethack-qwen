/* Freeze the wall clock NetHack sees, so replaying a game always reproduces it.
   NetHack's moon phase, night() and midnight() depend on the local time. */
#include <time.h>
#include <stdlib.h>
time_t time(time_t *t) {
    const char *s = getenv("NETHACK_FIXED_TIME");
    time_t v = s ? (time_t)atoll(s) : (time_t)1796799600;
    if (t) *t = v;
    return v;
}
