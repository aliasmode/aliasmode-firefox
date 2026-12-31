/*
How far a profile's clock is ahead of the computer's: "clock:offset" in the
config, in milliseconds, negative for a clock that is late. Every read of the
time of day adds it, and nothing else does: a TimeStamp counts as it always did.

In plain C, without an allocation or a library, as NSPR and SpiderMonkey read
the time before and without everything that MaskConfig.hpp needs.
*/

#ifndef camoucfg_ClockOffset_h
#define camoucfg_ClockOffset_h

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

// Finds the key in the parts of the config as they lie in the environment, in
// the order of MaskConfig::LoadJson(). Inside a string a quote is escaped, so
// only a key can match.
static inline int64_t ReadClockOffsetMs(void) {
  static const char kKey[] = "\"clock:offset\":";
  const size_t length = sizeof(kKey) - 1;
  size_t matched = 0;
  int64_t sign = 1;
  int64_t value = 0;
  for (int index = 1;; index++) {
    char name[32];
    snprintf(name, sizeof(name), "CAMOU_CONFIG_%d", index);
    const char* part = getenv(name);
    if (!part && index == 1) part = getenv("CAMOU_CONFIG");
    if (!part) return sign * value;
    for (; *part; part++) {
      const char c = *part;
      if (matched < length) {
        if (c == kKey[matched]) {
          matched++;
        } else if (c != ' ' || matched < length - 1) {
          matched = c == '"' ? 1 : 0;
        }
      } else if (c == '-') {
        sign = -1;
      } else if (c >= '0' && c <= '9') {
        value = value * 10 + (c - '0');
      } else if (c != ' ') {
        return sign * value;
      }
    }
  }
}

// Atomic, as the first reads can come from several threads; all find the same.
static inline int64_t ClockOffsetMs(void) {
  static int64_t sOffset = INT64_MIN;
  int64_t offset = __atomic_load_n(&sOffset, __ATOMIC_RELAXED);
  if (offset == INT64_MIN) {
    offset = ReadClockOffsetMs();
    __atomic_store_n(&sOffset, offset, __ATOMIC_RELAXED);
  }
  return offset;
}

#endif  // camoucfg_ClockOffset_h
