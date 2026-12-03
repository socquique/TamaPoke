#pragma once
#include <stdint.h>
#include <string.h>

// Heap bookkeeping for the Bluetooth sessions. Pure logic, tested in
// test/test_btheap.cpp; bttime.cpp feeds it ESP heap numbers.
//
// Every BLE session is a full init -> advertise -> deinit(false) cycle, so the
// free heap after a session should equal the free heap before it. A positive
// "lost" value is memory that was allocated by the cycle and never given back.

struct BtHeapLedger {
  uint32_t sessions = 0;
  uint32_t baseFree = 0;   // free heap before the first session
  uint32_t afterFirst = 0; // free heap after the first session (one-time allocations are in by then)
  uint32_t lastBefore = 0;
  uint32_t lastAfter = 0;
  int32_t lastLost = 0;    // bytes lost by the last session (negative: regained)
  int32_t totalLost = 0;   // bytes lost since the first session

  void begin(uint32_t freeBefore) {
    lastBefore = freeBefore;
    if (sessions == 0) baseFree = freeBefore;
  }
  // Call after the session is fully torn down and the idle task has had a moment
  // to free deleted tasks.
  void end(uint32_t freeAfter) {
    lastAfter = freeAfter;
    if (sessions == 0) afterFirst = freeAfter;
    lastLost = (int32_t)lastBefore - (int32_t)freeAfter;
    totalLost = (int32_t)baseFree - (int32_t)freeAfter;
    sessions++;
  }
  int32_t avgLost() const { return sessions ? totalLost / (int32_t)sessions : 0; }
  // Steady state: bytes lost per session after the first one, which also pays for
  // allocations that are made once and kept (e.g. the BLESecurity object).
  int32_t steadyLost() const {
    return sessions > 1 ? ((int32_t)afterFirst - (int32_t)lastAfter) / (int32_t)(sessions - 1) : 0;
  }
};

// "BTHEAP" or "BTHEAP <n>": how many back-to-back sessions without a phone to run.
// Returns 0 if the line is not a BTHEAP command or the count is malformed.
constexpr int kBtHeapDefault = 5;
constexpr int kBtHeapMax = 20;
inline int btHeapParse(const char *line) {
  if (!line || strncmp(line, "BTHEAP", 6) != 0) return 0;
  const char *p = line + 6;
  if (*p == 0) return kBtHeapDefault;
  if (*p != ' ') return 0;
  while (*p == ' ') p++;
  if (*p == 0) return kBtHeapDefault;
  int n = 0;
  for (; *p; p++) {
    if (*p < '0' || *p > '9') return 0;
    n = n * 10 + (*p - '0');
    if (n > 1000) n = 1000;  // no overflow on silly input; clamped below
  }
  if (n < 1) return 0;
  return n > kBtHeapMax ? kBtHeapMax : n;
}
