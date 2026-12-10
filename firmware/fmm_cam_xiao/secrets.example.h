// Copy this file to secrets.h (same folder) and fill in your networks.
// secrets.h is git-ignored: never commit real passwords.
// The board joins whichever network is in range; leave unused rows as "".
#pragma once

const char *WIFI_NETWORKS[][2] = {
    {"DORM_WIFI_NAME", "DORM_WIFI_PASSWORD"},
    {"IPHONE_HOTSPOT_NAME", "IPHONE_HOTSPOT_PASSWORD"},
    {"", ""},
};
