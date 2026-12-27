/* -*- Mode: C++; tab-width: 8; indent-tabs-mode: nil; c-basic-offset: 2 -*-
 * vim: set ts=8 sts=2 et sw=2 tw=80:
 * This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at http://mozilla.org/MPL/2.0/. */

// The functions of the C library of Windows: ucrtbase.dll 10.0.26100 on x64,
// with FMA3. js/src/builtin/UcrtMath.h has the others.

#include <algorithm>
#include <utility>

#include "ClaimedMathLibrary.h"
#include "builtin/UcrtMath.h"

namespace ClaimedMath {

namespace {

constexpr double kHalfPi = 0x1.921fb54442d18p0;
constexpr double kHalfPiRest = 0x1.1a62633145c07p-54;

// clang-format off
constexpr auto kAtanTop = std::to_array<double>({
    0x1.2a75ce41b9f87p-13, 0x1.f2d2116f053f2p-6, 0x1.c3de43db425cp-3,
    0x1.ca6be4c993b3cp-2, 0x1.12bcb0a9169f3p-2,
});
constexpr auto kAtanBottom = std::to_array<double>({
    0x1.3f197f1e85ed9p-5, 0x1.b2cb05bf9beffp-2, 0x1.699c644c48d2ep0,
    0x1.d372a17cdf5ap0, 0x1.9c1b08fda1eecp-1,
});
// atan(i / 256) from i = 16 on.
constexpr auto kAtanHead = std::to_array<double>({
    0x1.ff55bp-5, 0x1.0f99ep-4, 0x1.1f86dp-4, 0x1.2f719p-4, 0x1.3f59fp-4,
    0x1.4f3fdp-4, 0x1.5f232p-4, 0x1.6f03bp-4, 0x1.7ee18p-4, 0x1.8ebc5p-4,
    0x1.9e941p-4, 0x1.ae68ap-4, 0x1.be39ep-4, 0x1.ce07cp-4, 0x1.ddd21p-4,
    0x1.ed98cp-4, 0x1.fd5bap-4, 0x1.068d5p-3, 0x1.0e6adp-3, 0x1.16465p-3,
    0x1.1e1fap-3, 0x1.25f6ep-3, 0x1.2dcbdp-3, 0x1.359e8p-3, 0x1.3d6eep-3,
    0x1.453cep-3, 0x1.4d087p-3, 0x1.54d18p-3, 0x1.5c981p-3, 0x1.645bfp-3,
    0x1.6c1d4p-3, 0x1.73dbdp-3, 0x1.7b97bp-3, 0x1.8350bp-3, 0x1.8b06ep-3,
    0x1.92ba3p-3, 0x1.9a6a8p-3, 0x1.a217ep-3, 0x1.a9c23p-3, 0x1.b1696p-3,
    0x1.b90d7p-3, 0x1.c0ae5p-3, 0x1.c84bfp-3, 0x1.cfe65p-3, 0x1.d77d5p-3,
    0x1.df11p-3, 0x1.e6a14p-3, 0x1.ee2e1p-3, 0x1.f5b75p-3, 0x1.fd3d1p-3,
    0x1.025fap-2, 0x1.061eep-2, 0x1.09dc5p-2, 0x1.0d97ep-2, 0x1.1151ap-2,
    0x1.15097p-2, 0x1.18bf5p-2, 0x1.1c735p-2, 0x1.20255p-2, 0x1.23d56p-2,
    0x1.27837p-2, 0x1.2b2f7p-2, 0x1.2ed98p-2, 0x1.32818p-2, 0x1.36277p-2,
    0x1.39cb4p-2, 0x1.3d6d1p-2, 0x1.410cbp-2, 0x1.44aa4p-2, 0x1.4845ap-2,
    0x1.4bdeep-2, 0x1.4f75fp-2, 0x1.530adp-2, 0x1.569d8p-2, 0x1.5a2ep-2,
    0x1.5dbc3p-2, 0x1.61484p-2, 0x1.64d1fp-2, 0x1.68597p-2, 0x1.6bdeap-2,
    0x1.6f619p-2, 0x1.72e22p-2, 0x1.76607p-2, 0x1.79dc6p-2, 0x1.7d56p-2,
    0x1.80cd4p-2, 0x1.84422p-2, 0x1.87b4bp-2, 0x1.8b24dp-2, 0x1.8e929p-2,
    0x1.91fdep-2, 0x1.9566dp-2, 0x1.98cd5p-2, 0x1.9c316p-2, 0x1.9f93p-2,
    0x1.a2f23p-2, 0x1.a64eep-2, 0x1.a9a92p-2, 0x1.ad00fp-2, 0x1.b0564p-2,
    0x1.b3a91p-2, 0x1.b6f96p-2, 0x1.ba473p-2, 0x1.bd928p-2, 0x1.c0db4p-2,
    0x1.c4219p-2, 0x1.c7655p-2, 0x1.caa68p-2, 0x1.cde53p-2, 0x1.d1215p-2,
    0x1.d45aep-2, 0x1.d791fp-2, 0x1.dac67p-2, 0x1.ddf85p-2, 0x1.e127bp-2,
    0x1.e4548p-2, 0x1.e77ebp-2, 0x1.eaa65p-2, 0x1.edcb6p-2, 0x1.f0edep-2,
    0x1.f40ddp-2, 0x1.f72b2p-2, 0x1.fa45dp-2, 0x1.fd5ep-2, 0x1.0039cp-1,
    0x1.01c34p-1, 0x1.034b7p-1, 0x1.04d25p-1, 0x1.0657ep-1, 0x1.07dc3p-1,
    0x1.095f3p-1, 0x1.0ae0ep-1, 0x1.0c614p-1, 0x1.0de05p-1, 0x1.0f5e2p-1,
    0x1.10daap-1, 0x1.1255dp-1, 0x1.13cfbp-1, 0x1.15485p-1, 0x1.16bfap-1,
    0x1.1835ap-1, 0x1.19aa5p-1, 0x1.1b1dcp-1, 0x1.1c8fep-1, 0x1.1e00bp-1,
    0x1.1f704p-1, 0x1.20de8p-1, 0x1.224b7p-1, 0x1.23b71p-1, 0x1.25217p-1,
    0x1.268a9p-1, 0x1.27f26p-1, 0x1.2958ep-1, 0x1.2abe2p-1, 0x1.2c221p-1,
    0x1.2d84cp-1, 0x1.2ee62p-1, 0x1.30464p-1, 0x1.31a52p-1, 0x1.3302bp-1,
    0x1.345fp-1, 0x1.35bap-1, 0x1.3713dp-1, 0x1.386c5p-1, 0x1.39c39p-1,
    0x1.3b198p-1, 0x1.3c6e4p-1, 0x1.3dc1cp-1, 0x1.3f13fp-1, 0x1.4064fp-1,
    0x1.41b4ap-1, 0x1.43032p-1, 0x1.44506p-1, 0x1.459c6p-1, 0x1.46e72p-1,
    0x1.4830ap-1, 0x1.4978fp-1, 0x1.4acp-1, 0x1.4c05ep-1, 0x1.4d4a8p-1,
    0x1.4e8dep-1, 0x1.4fd01p-1, 0x1.5111p-1, 0x1.5250cp-1, 0x1.538f5p-1,
    0x1.54ccap-1, 0x1.5608dp-1, 0x1.5743cp-1, 0x1.587d8p-1, 0x1.59b6p-1,
    0x1.5aed6p-1, 0x1.5c239p-1, 0x1.5d589p-1, 0x1.5e8c6p-1, 0x1.5fbfp-1,
    0x1.60f08p-1, 0x1.6220dp-1, 0x1.634ffp-1, 0x1.647dep-1, 0x1.65aabp-1,
    0x1.66d66p-1, 0x1.6800ep-1, 0x1.692a4p-1, 0x1.6a527p-1, 0x1.6b798p-1,
    0x1.6c9f7p-1, 0x1.6dc44p-1, 0x1.6ee7fp-1, 0x1.700a7p-1, 0x1.712bep-1,
    0x1.724c3p-1, 0x1.736b6p-1, 0x1.74897p-1, 0x1.75a67p-1, 0x1.76c24p-1,
    0x1.77dd1p-1, 0x1.78f6bp-1, 0x1.7a0f4p-1, 0x1.7b26cp-1, 0x1.7c3d3p-1,
    0x1.7d528p-1, 0x1.7e66cp-1, 0x1.7f79ep-1, 0x1.808cp-1, 0x1.819dp-1,
    0x1.82adp-1, 0x1.83bbep-1, 0x1.84c9cp-1, 0x1.85d69p-1, 0x1.86e25p-1,
    0x1.87edp-1, 0x1.88f6bp-1, 0x1.89ff5p-1, 0x1.8b06fp-1, 0x1.8c0d9p-1,
    0x1.8d132p-1, 0x1.8e17ap-1, 0x1.8f1b3p-1, 0x1.901dbp-1, 0x1.911f3p-1,
    0x1.921fbp-1,
});
constexpr auto kAtanRest = std::to_array<double>({
    0x1.6e59fbd38db2cp-26, 0x1.4e3aa54dedf96p-25, 0x1.7e105ab1bda88p-25,
    0x1.8c5254d013fdp-27, 0x1.cf8ab3ad6267p-29, 0x1.9dca4bec80468p-26,
    0x1.3f4b5ec98a8dap-26, 0x1.b9d49619d81fep-25, 0x1.3017887460934p-27,
    0x1.11e3eca0b9944p-26, 0x1.4f3f73c5a332ep-26, 0x1.c71c8ae0e00a6p-26,
    0x1.7cde0f86fbdc7p-25, 0x1.70f328c889c72p-26, 0x1.c07ae9b994efep-26,
    0x1.0c8021d7b1698p-27, 0x1.35585edb8cb22p-25, 0x1.0842567b30e96p-24,
    0x1.99e811031472ep-24, 0x1.041821416bceep-25, 0x1.f6086e4dc96f4p-24,
    0x1.71a535c5f1b58p-27, 0x1.65f743fe63ca1p-24, 0x1.dbd733472d014p-24,
    0x1.d18cc4d8b0d1dp-24, 0x1.8c12553c8fb29p-24, 0x1.53b49e2e8f991p-24,
    0x1.7422ae148c141p-24, 0x1.e3ec269df56a8p-27, 0x1.ff6754e7e0ac9p-24,
    0x1.131267b1b5aadp-24, 0x1.d14fa403a94bcp-24, 0x1.2f396c089a3d8p-25,
    0x1.c731d78fa95bbp-24, 0x1.c50f385177399p-24, 0x1.f41409c6f2c2p-25,
    0x1.d2d90c4c39ecp-24, 0x1.80420696f2106p-25, 0x1.b40327943a2e8p-27,
    0x1.5d35e02f3d2a2p-25, 0x1.4a498288117bp-25, 0x1.35da119afb324p-25,
    0x1.14e85cdb9a908p-24, 0x1.38754e5547b9ap-25, 0x1.be40ae6ce3246p-24,
    0x1.0c993b3bea7e7p-24, 0x1.1d2dd89ac3359p-24, 0x1.1476603332c46p-25,
    0x1.f25901bac55b7p-24, 0x1.f881b7c826e28p-24, 0x1.441996d698d2p-24,
    0x1.407ac521ea089p-23, 0x1.2fb0c6c4b1723p-23, 0x1.ca135966a3e18p-23,
    0x1.b1218e4d646e4p-25, 0x1.d4e72a350d288p-25, 0x1.4617e2f04c329p-23,
    0x1.096ec41e8265p-25, 0x1.9f91f25773e6ep-24, 0x1.59c0820f1d674p-25,
    0x1.02bf7a2df1064p-25, 0x1.fb36bfc40508fp-23, 0x1.ea08f3f8dc892p-24,
    0x1.3ed6254656a0ep-24, 0x1.b83f5e5e69c58p-25, 0x1.d6ec2af768592p-23,
    0x1.493889a226f94p-25, 0x1.5ad8fa65279bap-23, 0x1.b615784d45434p-25,
    0x1.09a184368f145p-23, 0x1.61a2439b0d91cp-24, 0x1.ce1a65e39a978p-24,
    0x1.32a39a93b6a66p-23, 0x1.1c3699af804e7p-23, 0x1.75e0f4e44ede8p-26,
    0x1.f77ced1a7a83bp-23, 0x1.84e7f0cb1b5p-29, 0x1.ec6b838b02dfep-23,
    0x1.3ebf4dfbeda87p-23, 0x1.9397aed9cb475p-23, 0x1.07937bc239c54p-24,
    0x1.aa754553131b6p-23, 0x1.4a05d407c45dcp-24, 0x1.132231a206ddp-23,
    0x1.2d8ecfdd69c88p-24, 0x1.a852c74218606p-24, 0x1.71bf2baeebb5p-23,
    0x1.83d7db749182p-27, 0x1.ca50d92b6da14p-25, 0x1.6f5cde8530298p-26,
    0x1.f34319891074p-24, 0x1.0e8d241ccd80ap-24, 0x1.1535ac619e6c8p-24,
    0x1.7316041c36cd2p-24, 0x1.985a000637d8ep-24, 0x1.f2f29858c0a68p-25,
    0x1.879847f96d909p-23, 0x1.ab3d319e12e42p-23, 0x1.5088162dfc4c2p-24,
    0x1.05749a1cd9d8cp-25, 0x1.da65c6c6b8618p-26, 0x1.739bf7df1ad64p-25,
    0x1.bc31252aa334p-25, 0x1.e528191ad3aa8p-26, 0x1.929d93df19f18p-23,
    0x1.ff11eb693a08p-26, 0x1.55ae3f145a3ap-27, 0x1.cbcd8c6c0ca82p-24,
    0x1.0cb04d425d304p-24, 0x1.9adfcab5be678p-24, 0x1.93d90c5662508p-23,
    0x1.68489bd35ff4p-24, 0x1.586ed3da2b7ep-28, 0x1.7604d2e850eeep-23,
    0x1.ac1d12bfb53d8p-24, 0x1.9b3d46827474p-28, 0x1.fc5d68d10e53cp-24,
    0x1.8f9e51884becbp-23, 0x1.a87f0869c06d1p-23, 0x1.31e7279f685fap-23,
    0x1.6a8282f9719bp-27, 0x1.0d2724a8a44ep-25, 0x1.a60524b11ad4ep-23,
    0x1.75fdf832750fp-26, 0x1.cf06902e4cd36p-23, 0x1.e82422d4f6d1p-25,
    0x1.24a091063e6cp-26, 0x1.8a1a172dc6f38p-24, 0x1.29b6619f8a92dp-22,
    0x1.9274d9c1b70c8p-24, 0x1.0c34b1fbb793p-26, 0x1.639866c20eb5p-25,
    0x1.6d6d0f6832e9ep-23, 0x1.af54def99f25ep-22, 0x1.16cfc52a00262p-22,
    0x1.dcc1e83569c32p-23, 0x1.37f7a551ed425p-22, 0x1.f6360adc98887p-22,
    0x1.2c6ec8d35a2c1p-22, 0x1.bd44df84cb036p-23, 0x1.117cf826e310ep-22,
    0x1.ca533f332cfc9p-22, 0x1.0f208509dbc2ep-22, 0x1.cd07d93c945dep-23,
    0x1.57bdfd67e6d72p-22, 0x1.aab89c516c658p-24, 0x1.3e823b1a1b8ap-25,
    0x1.307464a9d6d3cp-23, 0x1.c5993cd438843p-22, 0x1.ba2fca02ab554p-22,
    0x1.01a5b6983a268p-23, 0x1.273d1b350efc8p-25, 0x1.64c238c37b0c6p-23,
    0x1.aded07370a3p-25, 0x1.78091197eb47ep-23, 0x1.4b0f245e0dabcp-24,
    0x1.080d9794e2eafp-22, 0x1.d4ec242b60c76p-23, 0x1.221d2f940caap-27,
    0x1.cdbc42b2bba5cp-24, 0x1.cce37bb44084p-25, 0x1.6c1d999cf1ddp-22,
    0x1.bed8a07eb087p-26, 0x1.69ed88f490e3cp-24, 0x1.cd41719b73efp-25,
    0x1.cbc4ac95b41b7p-22, 0x1.238f1b890f5d7p-22, 0x1.50c4282259cc4p-24,
    0x1.713d2de87b3e2p-22, 0x1.1d5a7d2255276p-23, 0x1.c0dfd48227ac1p-22,
    0x1.1c964dab76753p-22, 0x1.6de56d5704496p-23, 0x1.4aeb71fd19968p-23,
    0x1.fbf91c57b1918p-23, 0x1.d6bef7fbe5d9ap-22, 0x1.464d3dc249066p-22,
    0x1.638e2ec4d9073p-22, 0x1.16f4a7247ea7cp-24, 0x1.1a0a740f1d44p-28,
    0x1.6edbb0114a33cp-23, 0x1.dbee8bf1d513cp-24, 0x1.5b8bdb0248f73p-22,
    0x1.7de3d3f5eac64p-22, 0x1.ee24187ae448ap-23, 0x1.e06c591ec5192p-22,
    0x1.4e3861a332738p-24, 0x1.a9599dcc2bfe4p-24, 0x1.f732fbad43468p-25,
    0x1.eb9f573b727d9p-22, 0x1.8b212a2eb9897p-22, 0x1.384884c167215p-22,
    0x1.0e2d363020051p-22, 0x1.2820879fbd022p-22, 0x1.a1ab9893e4b3p-22,
    0x1.2d1b817a24478p-23, 0x1.15d7b8ded4878p-25, 0x1.8968f9db3a5e4p-24,
    0x1.71c4171fe135fp-22, 0x1.6d80f605d0d8cp-22, 0x1.c91f04369159p-24,
    0x1.39f8a15fce2b2p-23, 0x1.55beda9d94b8p-27, 0x1.b12c15d60949ap-23,
    0x1.24167b312bfe3p-22, 0x1.0ab8633070277p-22, 0x1.54554ebbc80eep-23,
    0x1.0204aef5a4bb8p-25, 0x1.8af08c679cf2cp-22, 0x1.0852a330ae6c8p-22,
    0x1.6d3eb9ec32916p-23, 0x1.685cb7fcbbafep-23, 0x1.1f751c1e0bd95p-22,
    0x1.705b1b0f7256p-26, 0x1.b98d8d808ca92p-22, 0x1.2ea22c75cc98p-25,
    0x1.7aba62bca035p-22, 0x1.d73833442278cp-22, 0x1.5a5ca1fb18bf9p-22,
    0x1.1a6092b6ecf28p-25, 0x1.44fd049aac104p-24, 0x1.c114fd8df518p-29,
    0x1.5972f130feae5p-22, 0x1.ca034a55fe198p-24, 0x1.6e2b149990227p-22,
    0x1.b00000294592cp-24, 0x1.8b9bdc442620ep-22, 0x1.d94fdfabf3e4ep-23,
    0x1.5db30b145ad9ap-23, 0x1.e3e1eb95022bp-23, 0x1.d5b8b45442bd6p-22,
    0x1.7a046231ecd2ep-22, 0x1.feafe3ef55232p-22, 0x1.839e7bfd78267p-22,
    0x1.45cf49d6fa9p-25, 0x1.be3132b27f38p-27, 0x1.533980bb84f9fp-22,
    0x1.889e2ce3ba39p-26, 0x1.f7778c3ad0cc8p-24, 0x1.46660cec4eba2p-23,
    0x1.5110b4611a626p-23,
});
// clang-format on

// ln(1 + i / 256), from the series of the inverse hyperbolic tangent of
// i / (512 + i), with 100 bits behind the point.
constexpr auto kLogs = [] {
  std::array<double, 257> logs{};
  for (unsigned i = 0; i < logs.size(); i++) {
    unsigned __int128 power =
        (static_cast<unsigned __int128>(2) << 100) * i / (512 + i);
    unsigned __int128 sum = 0;
    for (unsigned n = 1; power; n += 2) {
      sum += power / n;
      power = power * i / (512 + i) * i / (512 + i);
    }
    logs[i] = static_cast<double>(static_cast<uint64_t>(sum >> 47)) * 0x1p-53 +
              static_cast<double>(static_cast<uint64_t>(sum) & 0x7fffffffffff) *
                  0x1p-100;
  }
  return logs;
}();

struct Windows {
  static double Sin(double x) { return ucrt_sin(x); }
  static SineAndCosine<double> SinAndCos(double x) {
    return {ucrt_sin(x), ucrt_cos(x)};
  }
  static double Tan(double x) { return ucrt_tan(x); }

  MOZ_ALWAYS_INLINE static double Atan(double x) {
    const double y = std::abs(x);
    double t = y;
    double angle = 0;
    double rest = 0;
    if (y > 2.4375) {
      if (y > 0x1.0dcp62) {
        return NegateIf(x < 0, kHalfPi);
      }
      t = -1.0 / y;
      angle = kHalfPi;
      rest = 0x1.1a62633145c06p-54;
    } else if (y > 1.1875) {
      t = (y - 1.5) / Fma(1.5, y, 1.0);
      angle = 0x1.f730bd281f69bp-1;
      rest = 0x1.007887af0cbbcp-56;
    } else if (y > 0.6875) {
      t = (y - 1.0) / (y + 1.0);
      angle = kHalfPi / 2;
      rest = 0x1.1a62633145c06p-55;
    } else if (y > 0.4375) {
      t = ((y + y) - 1.0) / (y + 2.0);
      angle = 0x1.dac670561bb4fp-2;
      rest = 0x1.a2b7f222f65ep-56;
    }
    const double z = t * t;
    const double p = Polynomial(kAtanTop, z) * (z * t);
    const double q = Polynomial(kAtanBottom, z);
    return NegateIf(x < 0, angle - ((p / q - rest) - t));
  }

  MOZ_ALWAYS_INLINE static double Atan2(double y, double x) {
    double u = std::abs(x);
    double v = std::abs(y);
    const int difference = Exponent(v) - Exponent(u);
    if (difference > 56) {
      return NegateIf(y < 0, kHalfPi);
    }
    if (difference < -28 && x > 0) {
      return y / u;
    }
    if (difference < -56) {
      return NegateIf(y < 0, kHalfPi * 2);
    }
    const bool swap = u < v;
    if (swap) {
      std::swap(u, v);
    }
    // atan(v / u) = angle + rest
    const double quotient = v / u;
    double angle = 0;
    double rest = quotient;
    if (quotient > 0.0625) {
      const int index = static_cast<int>(Fma(256, quotient, 0.5));
      const double c = index * 0x1p-8;
      const double scale =
          Double(static_cast<uint64_t>(2046 - Exponent(u)) << 52);
      u *= scale;
      v *= scale;
      const double head = Double(Bits(u) & 0xfffffffff8000000);
      const double r = Fma(-c, u - head, Fma(-head, c, v)) / Fma(v, c, u);
      const double z = r * r;
      const double p = Fma(-0x1.99992b9802d7dp-3, z, 0x1.5555555550877p-2) * z;
      const size_t entry = static_cast<size_t>(index - 16);
      angle = kAtanHead[entry];
      rest = Fma(-r, p, kAtanRest[entry] + r);
    } else if (quotient >= 1e-8) {
      const double z = quotient * quotient;
      const double u_head = Head(u);
      const double head = Head(quotient);
      const double t = Fma(-u, quotient - head,
                           Fma(-head, u - u_head, Fma(-u_head, head, v)));
      double p = Fma(-0x1.70c3192d751c2p-4, z, 0x1.c718839b8c4ebp-4);
      p = Fma(-p, z, 0x1.2492482bd6be1p-3);
      p = Fma(-p, z, 0x1.99999999643a3p-3);
      p = Fma(-p, z, 0x1.5555555555538p-2);
      rest = Fma(-(z * quotient), p, t / u) + quotient;
    }
    if (swap) {
      angle = kHalfPi - angle;
      rest = kHalfPiRest - rest;
    }
    if (x < 0) {
      angle = 0x1.921fb5p1 - angle;
      rest = 0x1.110b4611a6263p-25 - rest;
    }
    return NegateIf(y < 0, angle + rest);
  }

  MOZ_ALWAYS_INLINE static double Hypot(double x, double y) {
    return std::sqrt(x * x + y * y);
  }

  // The sine and the cosine of r in [-pi/4, pi/4], good enough for a float.
  // x = n pi/2 + r for x > 0, good enough for a float.
  struct Short {
    double r;
    int n;
  };
  MOZ_ALWAYS_INLINE static Short ShortReduced(double x) {
    if (x >= 16779436) {
      const Reduced a = ReduceByHalfPi(x);
      return {a.r, a.quadrant};
    }
    const int n = static_cast<int>(Fma(x, 0x1.45f306dc9c883p-1, 0.5));
    return {Fma(-n, 0x1.921fb544p+0, x) - n * 0x1.0b4611a626331p-34, n};
  }

  MOZ_ALWAYS_INLINE static double ShortSin(double r) {
    const double z = r * r;
    return Fma(Polynomial<4>({0x1.71de3a556c734p-19, -0x1.a01a01a01a01ap-13,
                              0x1.1111111111111p-7, -0x1.5555555555555p-3},
                             z),
               r * z, r);
  }

  MOZ_ALWAYS_INLINE static double ShortCos(double r) {
    const double z = r * r;
    return Fma(Polynomial<4>({-0x1.27e4fb7789f5cp-22, 0x1.a01a01a01a019p-16,
                              -0x1.6c16c16c16c16p-10, 0x1.5555555555555p-5},
                             z),
               z * z, 1.0 - z * 0.5);
  }

  MOZ_ALWAYS_INLINE static SineAndCosine<float> SinAndCosf(float x) {
    const double y = x;
    const double ay = std::abs(y);
    if (ay < 0x1p-13) {
      return {x, 1};
    }
    double sine;
    double cosine;
    if (ay > kHalfPi / 2) {
      const auto [r, n] = ShortReduced(ay);
      sine = n & 1 ? ShortCos(r) : ShortSin(r);
      sine = NegateIf((x < 0) != ((n & 2) != 0), sine);
      cosine = NegateIf((n + 1) & 2, n & 1 ? ShortSin(r) : ShortCos(r));
    } else if (ay >= 0x1p-7) {
      sine = ShortSin(y);
      cosine = ShortCos(y);
    } else {
      sine = Fma(-(y * y * y), 0x1.5555555555555p-3, y);
      cosine = Fma(-(y * 0.5), y, 1.0);
    }
    return {static_cast<float>(sine), static_cast<float>(cosine)};
  }

  MOZ_ALWAYS_INLINE static float Tanf(float x) {
    const double ax = std::abs(double{x});
    const auto [r, n] = ax > kHalfPi / 2 ? ShortReduced(ax) : Short{ax, 0};
    const double z = r * r;
    const double tangent =
        Fma(z * r,
            Fma(-0x1.19dba6efd6aadp-6, z, 0x1.8a8b0da56cb17p-2) /
                Polynomial<3>({0x1.2e29003c692d9p-6, -0x1.07266d7b3511bp-1,
                               0x1.27e84a3e73a2ep+0},
                              z),
            r);
    return static_cast<float>(
        NegateIf(std::signbit(x), n & 1 ? -1.0 / tangent : tangent));
  }

  // asin(x) / x - 1 with the square z of x in [0, 1/4].
  MOZ_ALWAYS_INLINE static float AsinTail(float z) {
    float p = Fma(-z, 0x1.039cd6p-8f, -0x1.b67fc2p-7f);
    p = Fma(p, z, -0x1.cf17bap-5f);
    p = Fma(p, z, 0x1.7929b8p-3f);
    return p * z / Fma(-z, 0x1.ac3e1ap-1f, 0x1.1adf4ap+0f);
  }
  // A square root in two parts. The first has 12 bits.
  struct Root {
    float head;
    float tail;
  };
  MOZ_ALWAYS_INLINE static Root Split(float root, float square) {
    const float head =
        std::bit_cast<float>(std::bit_cast<uint32_t>(root) & 0xffff0000);
    return {head, Fma(-head, head, square) / (head + root)};
  }

  MOZ_ALWAYS_INLINE static float Asinf(float x) {
    const float ax = std::abs(x);
    if (ax < 0x1p-14f) {
      return x;
    }
    if (ax < 0.5f) {
      return std::copysign(Fma(AsinTail(ax * ax), ax, ax), x);
    }
    if (ax == 1) {
      return std::copysign(0x1.921fb6p+0f, x);
    }
    constexpr float kQuarterPi = 0x1.921fb4p-1f;
    const float square = (1 - ax) * 0.5f;
    const float root = std::sqrt(square);
    const Root parts = Split(root, square);
    const float tail = 0x1.4442dp-24f - (parts.tail + parts.tail);
    const float rest = Fma(root + root, AsinTail(square), -tail) -
                       (kQuarterPi - (parts.head + parts.head));
    return std::copysign(kQuarterPi - rest, x);
  }

  MOZ_ALWAYS_INLINE static float Acosf(float x) {
    const float ax = std::abs(x);
    if (ax < 0x1p-26f) {
      return 0x1.921fb6p+0f;
    }
    if (ax < 0.5f) {
      const double tail = AsinTail(ax * ax) * x;
      return static_cast<float>(kHalfPi - (x - (kHalfPiRest - tail)));
    }
    if (ax == 1) {
      return x > 0 ? 0 : 0x1.921fb6p+1f;
    }
    const float square = (1 - ax) * 0.5f;
    const float root = std::sqrt(square);
    const float tail = AsinTail(square);
    if (x < 0) {
      const double angle = (root * tail - kHalfPiRest) + root;
      return static_cast<float>(2 * kHalfPi - (angle + angle));
    }
    const Root parts = Split(root, square);
    return Fma(tail, root + root, parts.tail + parts.tail) +
           (parts.head + parts.head);
  }

  // e^x
  MOZ_ALWAYS_INLINE static float ShortExp(double x) {
    constexpr double kShift = 0x1.8p52;
    const double n = (x * 0x1.71547652b82fep6 + kShift) - kShift;
    const double r = Fma(-n, 0x1.62e42fefa39efp-7, x);
    const double scale = PowerOfTwo(static_cast<int>(n) * 2);
    return static_cast<float>(
        Fma(Fma(r * r, Fma(0x1.5555555555555p-3, r, 0.5), r), scale, scale));
  }
  MOZ_ALWAYS_INLINE static float Expf(float x) { return ShortExp(x); }

  MOZ_ALWAYS_INLINE static float Logf(float x) {
    if (const float r = x - 1; std::abs(r) < 0.0625f) {
      const float u = r / (2 + r);
      const float w = u + u;
      const float z = w * w;
      return r + Fma(Fma(z, 0x1.99999ap-7f, 0x1.555556p-4f), w * z, -(r * u));
    }
    const uint32_t bits = std::bit_cast<uint32_t>(x);
    const uint32_t fraction = bits & 0x7fffff;
    const int e = static_cast<int>(bits >> 23) - 127;
    const uint32_t part = (fraction + 0x8000) >> 16;
    const float nearest = 1 + part / 128.0f;
    const float r =
        (nearest - std::bit_cast<float>(fraction | 0x3f800000)) * (1 / nearest);
    const float p = Fma(Fma(0x1.555556p-2f, r, 0.5f), r * r, r);
    // The logarithm of |nearest| as the sum of two.
    const double log = kLogs[2 * part];
    const float head = std::bit_cast<float>(
        std::bit_cast<uint32_t>(static_cast<float>(log)) & 0xfffff000);
    const float rest =
        static_cast<float>(Double(Bits(log - head) & ~uint64_t{0x1fffffff}));
    return Fma(0x1.62ep-1f, e, head) + (Fma(0x1.0bfbe8p-15f, e, -p) + rest);
  }

  MOZ_ALWAYS_INLINE static float Powf(float x, float y) {
    if (const double r = double{x} - 1; std::abs(r) < 0.0625) {
      const double u = r / (r + 2);
      const double w = u + u;
      const double z = w * w;
      const double cube = w * z;
      const double high = z * 0x1.c8034c85dfffp-12 + 0x1.2492307f1519fp-9;
      const double low = z * 0x1.9999999bac6d4p-7 + 0x1.55555555554e6p-4;
      return ShortExp((r + (z * z * cube * high + cube * low - u * r)) * y);
    }
    const uint64_t fraction = Bits(x) & kFractionBits;
    const uint64_t part = (fraction + 0x80000000000) >> 44;
    const double nearest = 1 + static_cast<double>(part) / 256;
    const double r =
        (nearest - Double(fraction | 0x3ff0000000000000)) * (1 / nearest);
    const double log = (Exponent(x) - 1023) * 0x1.62e42fefa39efp-1 +
                       kLogs[part] -
                       r * Fma(Fma(0x1.5555555555555p-2, r, 0.5), r, 1.0);
    return ShortExp(log * y);
  }

  MOZ_ALWAYS_INLINE static float Cbrtf(float x) {
    int exponent;
    float m = std::frexp(std::abs(x), &exponent);
    while (exponent % 3) {
      exponent++;
      m *= 0.5f;
    }
    // One step of Halley's method from a quotient of polynomials.
    const float root =
        ((m * 0x1.f3482cp-3f + 0x1.ea8826p-1f) * m + 0x1.43419ep-4f) /
        (m + 0x1.1e54b4p-2f);
    const float step = m * 1.5f / (m * 0.5f / root + root * root);
    return std::copysign(std::ldexp((step + root) * 0.5f, exponent / 3), x);
  }
};

}  // namespace

const Library& WindowsLibrary() { return LibraryOf<Windows>(); }

}  // namespace ClaimedMath
