#pragma once
#include <Arduino.h>

// Wi-Fi NTP time sync. Credentials live in NVS (namespace "nettime"), never
// in firmware. Safe to call with no creds or with the radio down: it must not
// block boot for more than the hard timeouts, and must not crash on failure.

bool netTimeHasCreds();
void netTimeSetSsid(const String &ssid);
void netTimeSetPass(const String &pass);
void netTimeClear();
String netTimeSsid();  // empty if unset; never returns the password

// Connect, SNTP, set the software (and PCF, if present) clock via rtcSetEpoch.
// Turns the radio off afterwards. Returns true only if a plausible epoch was
// obtained. Logs the result on Serial.
bool netTimeSync();

// Same attempt on a background task, so a slow or missing network never holds up
// the UI. Nothing is applied here: poll netTimeAsyncTake() from the loop task and
// apply the epoch with rtcSetEpoch()/Pet::syncClock() there.
enum NetTimeAsync { NT_IDLE, NT_RUNNING, NT_OK, NT_FAIL };
bool netTimeStartAsync();  // false: no credentials, already running, or no task
bool netTimeBusy();        // an attempt is in flight (keep BLE and light sleep off)
// NT_RUNNING / NT_IDLE while waiting. NT_OK (*epoch is set) or NT_FAIL is
// returned once, then the state goes back to NT_IDLE.
NetTimeAsync netTimeAsyncTake(uint32_t *epoch);

// Queue the sketch's manual Wi-Fi -> BLE flow (returns to UI before starting).
void requestTimeResync();

// Serial provisioning: WIFISSID, WIFIPASS, WIFICLR, WIFISYNC, WIFI?
// Returns true if the line was a Wi-Fi command (whether OK or ERR).
bool netSerialCommand(const String &line);
