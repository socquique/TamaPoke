#include "framework.h"
#include "../btheap.h"

// Heap bookkeeping for Bluetooth sessions (the NimBLE glue is in bttime.cpp).

TEST(BtHeap, ParseCommand) {
  CHECK_EQ(btHeapParse("BTHEAP"), kBtHeapDefault);
  CHECK_EQ(btHeapParse("BTHEAP "), kBtHeapDefault);
  CHECK_EQ(btHeapParse("BTHEAP 1"), 1);
  CHECK_EQ(btHeapParse("BTHEAP 7"), 7);
  CHECK_EQ(btHeapParse("BTHEAP   12"), 12);
  CHECK_EQ(btHeapParse("BTHEAP 20"), 20);
  CHECK_EQ(btHeapParse("BTHEAP 21"), kBtHeapMax);        // clamped
  CHECK_EQ(btHeapParse("BTHEAP 99999999999"), kBtHeapMax);  // no overflow
}
TEST(BtHeap, ParseRejectsNonsense) {
  CHECK_EQ(btHeapParse(nullptr), 0);
  CHECK_EQ(btHeapParse(""), 0);
  CHECK_EQ(btHeapParse("BTHEAP 0"), 0);
  CHECK_EQ(btHeapParse("BTHEAP x"), 0);
  CHECK_EQ(btHeapParse("BTHEAP -3"), 0);
  CHECK_EQ(btHeapParse("BTHEAP 3x"), 0);
  CHECK_EQ(btHeapParse("BTHEAPS"), 0);
  CHECK_EQ(btHeapParse("BTSYNC"), 0);
}
TEST(BtHeap, LeakFreeSessionsReadZero) {
  BtHeapLedger l;
  for (int i = 0; i < 4; i++) {
    l.begin(200000);
    l.end(200000);
    CHECK_EQ(l.lastLost, 0);
  }
  CHECK_EQ(l.sessions, 4u);
  CHECK_EQ(l.totalLost, 0);
  CHECK_EQ(l.avgLost(), 0);
  CHECK_EQ(l.steadyLost(), 0);
}
TEST(BtHeap, LeakIsMeasuredPerSessionAndInTotal) {
  BtHeapLedger l;
  uint32_t heap = 180000;
  for (int i = 0; i < 5; i++) {
    l.begin(heap);
    heap -= 2000;  // each session keeps 2000 bytes
    l.end(heap);
    CHECK_EQ(l.lastLost, 2000);
  }
  CHECK_EQ(l.totalLost, 10000);
  CHECK_EQ(l.avgLost(), 2000);
  CHECK_EQ(l.steadyLost(), 2000);
}
TEST(BtHeap, SteadyLostIgnoresOneTimeAllocations) {
  BtHeapLedger l;
  uint32_t heap = 180000;
  l.begin(heap); heap -= 5000; l.end(heap);  // first session also keeps one-time objects
  for (int i = 0; i < 3; i++) { l.begin(heap); heap -= 300; l.end(heap); }
  CHECK_EQ(l.totalLost, 5900);
  CHECK_EQ(l.steadyLost(), 300);
  CHECK_EQ(l.avgLost(), 1475);
}
TEST(BtHeap, RegainedMemoryIsNegativeLoss) {
  BtHeapLedger l;
  l.begin(100000);
  l.end(100500);
  CHECK_EQ(l.lastLost, -500);
  CHECK_EQ(l.totalLost, -500);
}
TEST(BtHeap, BaselineIsTheFirstSessionOnly) {
  BtHeapLedger l;
  l.begin(150000); l.end(149000);
  l.begin(149000); l.end(148500);
  CHECK_EQ(l.baseFree, 150000u);
  CHECK_EQ(l.totalLost, 1500);
}
