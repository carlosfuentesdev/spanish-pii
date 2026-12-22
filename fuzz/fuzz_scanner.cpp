// libFuzzer target: runs the scanner on arbitrary bytes and checks its
// invariants. Built with -fsanitize=fuzzer,address,undefined in CI.
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <string_view>

#include "scanner.hpp"

namespace {

bool revalidates(const spii::Span& s) {
    switch (s.kind) {
        case spii::DNI: return spii::valid_dni(s.canonical);
        case spii::NIE: return spii::valid_nie(s.canonical);
        case spii::CIF: return spii::valid_cif(s.canonical);
        case spii::NSS: return spii::valid_nss(s.canonical);
        case spii::CCC: return spii::valid_ccc(s.canonical);
        case spii::IBAN: return spii::valid_iban_es(s.canonical);
        case spii::CARD: return spii::valid_card(s.canonical);
        default: return !s.canonical.empty();
    }
}

}  // namespace

extern "C" int LLVMFuzzerTestOneInput(const std::uint8_t* data, std::size_t size) {
    if (size == 0) return 0;
    // First byte selects the kinds; the rest is the text.
    const std::uint32_t mask = static_cast<std::uint32_t>(data[0]) | (static_cast<std::uint32_t>(data[0] & 3) << 8);
    const std::string_view text(reinterpret_cast<const char*>(data + 1), size - 1);
    const auto spans = spii::scan(text, mask);
    std::size_t last = 0;
    for (const auto& s : spans) {
        if (s.start < last || s.end <= s.start || s.end > text.size()) std::abort();
        if (s.kind >= spii::KIND_COUNT || !(mask & (1u << s.kind))) std::abort();
        if (!revalidates(s)) std::abort();
        last = s.end;
    }
    // Scanning is deterministic.
    if (spii::scan(text, mask).size() != spans.size()) std::abort();
    return 0;
}
