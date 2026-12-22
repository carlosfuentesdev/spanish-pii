// spanish-pii: detection of Spanish personal identifiers in UTF-8 text.
//
// The scanner is plain C++17 with no Python dependency, so it can be unit
// tested, fuzzed and run under sanitizers on its own. The Python bindings
// live in bindings.cpp.
//
// Matching rules are documented in docs/detection-rules.md and are mirrored
// exactly by the pure-Python reference implementation (spanish_pii/_pure.py).
// The test suite compares both implementations on random input.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace spii {

// Order matters: when two matches start at the same position and have the
// same length, the lower value wins.
enum Kind : std::uint8_t {
    IBAN = 0,
    CCC,
    CARD,
    NSS,
    NIE,
    CIF,
    DNI,
    PHONE,
    PLATE,
    EMAIL,
    KIND_COUNT
};

constexpr std::uint32_t ALL_KINDS = (1u << KIND_COUNT) - 1u;

const char* kind_name(Kind kind) noexcept;

struct Span {
    std::size_t start;  // byte offset, inclusive
    std::size_t end;    // byte offset, exclusive
    Kind kind;
    std::string canonical;  // normalised value, e.g. "12345678Z"
};

// Returns validated, non-overlapping matches sorted by start offset.
// `mask` selects kinds: bit i enables Kind i.
std::vector<Span> scan(std::string_view text, std::uint32_t mask = ALL_KINDS);

// Validators. They take the canonical form (no separators, upper case).
bool valid_dni(std::string_view c) noexcept;
bool valid_nie(std::string_view c) noexcept;
bool valid_cif(std::string_view c) noexcept;
bool valid_nss(std::string_view c) noexcept;
bool valid_ccc(std::string_view c) noexcept;
bool valid_iban_es(std::string_view c) noexcept;
bool valid_card(std::string_view c) noexcept;

}  // namespace spii
