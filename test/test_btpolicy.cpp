#include "framework.h"
#include "../btpolicy.h"

// Rules for who may set the time over Bluetooth (the NimBLE glue is in bttime.cpp).

TEST(BtPolicy, NewBondsOnlyInThePairingWindow) {
  CHECK(btBondingAllowed(true));    // BTPAIR / BOOT long press
  CHECK(!btBondingAllowed(false));  // boot window, BTSYNC, WIFISYNC fallback
}
TEST(BtPolicy, TimeNeedsAnEncryptedBondedLink) {
  CHECK(btLinkMayCarryTime(true, true));
  CHECK(!btLinkMayCarryTime(true, false));   // Just Works stranger: encrypted only
  CHECK(!btLinkMayCarryTime(false, true));
  CHECK(!btLinkMayCarryTime(false, false));
}
TEST(BtPolicy, UnbondedPairingOutsideTheWindowIsDropped) {
  // sync window: a stranger that pairs ends up encrypted but not bonded -> drop
  CHECK(btDropAfterAuth(false, true, false));
  // a bonded phone reconnecting (keys restored) is kept
  CHECK(!btDropAfterAuth(false, true, true));
  // nothing to drop while not encrypted (failed or not started)
  CHECK(!btDropAfterAuth(false, false, false));
  // inside the pairing window the first encryption event is not yet "bonded": keep
  CHECK(!btDropAfterAuth(true, true, false));
  CHECK(!btDropAfterAuth(true, true, true));
}
TEST(BtPolicy, PairingWindowFollowsBondingFlag) {
  // The flag we offer during pairing is exactly "the owner opened the window".
  for (bool pairWindow : { false, true }) CHECK_EQ(btBondingAllowed(pairWindow), pairWindow);
}
