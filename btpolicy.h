#pragma once

// Who may set the time over Bluetooth. Pure rules, tested in test/test_btpolicy.cpp;
// bttime.cpp applies them to the NimBLE link.
//
// Just Works pairing has no PIN, so anyone in range could pair and then count as
// "bonded". Therefore new bonds are only possible while the owner has asked for
// it: the BTPAIR window (serial BTPAIR, or a long press of BOOT on the 1.75C).
// In every other window (boot, BTSYNC, WIFISYNC fallback) only phones that are
// already bonded are served.

// May a new pairing create a bond? (BLE "bonding" flag we offer during pairing.)
constexpr bool btBondingAllowed(bool pairWindow) { return pairWindow; }

// May this link carry a time (a write, or reading the phone's Current Time)?
constexpr bool btLinkMayCarryTime(bool encrypted, bool bonded) { return encrypted && bonded; }

// After encryption came up: drop the link? An encrypted but not bonded link outside
// the pairing window is a new pairing that must be refused. (A bonded phone
// reconnecting restores its keys and reports bonded; a pairing that is allowed to
// bond only reports bonded after the keys are exchanged, so inside the pairing
// window nothing is dropped here.)
constexpr bool btDropAfterAuth(bool pairWindow, bool encrypted, bool bonded) {
  return encrypted && !bonded && !pairWindow;
}
