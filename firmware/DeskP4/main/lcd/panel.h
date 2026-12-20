#pragma once
#include "view.h"

namespace desk::lcd {
// A panel consumes logical RGB565 rectangles. A DSI implementation can scale
// this surface into Viewport::fit(800,480), using the same map for touch.
bool panelBegin();
bool panelWrite(const Frame &frame, Region area);
}
