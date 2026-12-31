/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this file,
 * You can obtain one at http://mozilla.org/MPL/2.0/. */

#ifndef ClaimedClipboardHtml_h
#define ClaimedClipboardHtml_h

#include "MaskConfig.hpp"
#include "nsReadableUtils.h"
#include "nsString.h"

// AliasMode: the HTML of the clipboard as a page of a claimed system reads it.
// Firefox on Windows hands a page the frame of the clipboard's HTML format;
// on macOS and Linux a page reads what was copied. The computer's clipboard
// stays as it is, for the other programs.

namespace ClaimedClipboardHtml {

inline void Frame(nsAString& aHtml) {
  const auto claimed = MaskConfig::ClaimedOS();
  if (claimed == MaskConfig::SpoofedOS::None || aHtml.IsEmpty()) {
    return;
  }
  constexpr auto kWindowsStart = u"<html><body>\n<!--StartFragment-->"_ns;
  constexpr auto kWindowsEnd = u"<!--EndFragment-->\n</body>\n</html>"_ns;
#if defined(XP_WIN)
  // Another program's HTML has its own frame and stays.
  if (!StringBeginsWith(aHtml, kWindowsStart) ||
      !StringEndsWith(aHtml, kWindowsEnd)) {
    return;
  }
  aHtml.Cut(aHtml.Length() - kWindowsEnd.Length(), kWindowsEnd.Length());
  aHtml.Cut(0, kWindowsStart.Length());
#elif defined(XP_MACOSX)
  // The frame that Firefox on macOS writes for the other programs.
  constexpr auto kMacStart =
      u"<html><head><meta http-equiv=\"content-type\" "
      u"content=\"text/html; charset=utf-8\"></head><body>"_ns;
  constexpr auto kMacEnd = u"</body></html>"_ns;
  if (StringBeginsWith(aHtml, kMacStart) && StringEndsWith(aHtml, kMacEnd)) {
    aHtml.Cut(aHtml.Length() - kMacEnd.Length(), kMacEnd.Length());
    aHtml.Cut(0, kMacStart.Length());
  }
#endif
  if (claimed == MaskConfig::SpoofedOS::Windows) {
    aHtml.Insert(kWindowsStart, 0);
    aHtml.Append(kWindowsEnd);
  }
}

}  // namespace ClaimedClipboardHtml

#endif
