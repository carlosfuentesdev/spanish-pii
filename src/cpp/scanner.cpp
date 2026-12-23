// See scanner.hpp and docs/detection-rules.md.
//
// Each detector mirrors one regular expression of the pure-Python reference
// implementation and reproduces Python's re.finditer semantics:
//   * a candidate may start only where the previous byte is not an ASCII
//     letter or digit (the regex lookbehind);
//   * the first alternative that matches structurally, including the closing
//     boundary, is taken;
//   * the validator runs afterwards, and the scan resumes at the end of the
//     structural match whether or not the validator accepted it.
// Matches from all detectors are then merged: earlier start first, then the
// longer match, then the lower Kind value; overlapping matches are dropped.
#include "scanner.hpp"

#include <algorithm>
#include <utility>

namespace spii {
namespace {

inline bool is_digit(unsigned char c) noexcept { return c >= '0' && c <= '9'; }
inline bool is_upper(unsigned char c) noexcept { return c >= 'A' && c <= 'Z'; }
inline bool is_lower(unsigned char c) noexcept { return c >= 'a' && c <= 'z'; }
inline bool is_alpha(unsigned char c) noexcept { return is_upper(c) || is_lower(c); }
inline bool is_alnum(unsigned char c) noexcept { return is_digit(c) || is_alpha(c); }
inline unsigned char to_upper(unsigned char c) noexcept {
    return is_lower(c) ? static_cast<unsigned char>(c - 'a' + 'A') : c;
}
inline bool in_set(unsigned char c, const char* set) noexcept {
    if (c == 0) return false;
    for (const char* p = set; *p != '\0'; ++p) {
        if (static_cast<unsigned char>(*p) == c) return true;
    }
    return false;
}

// Bounds-checked byte access: returns 0 past the end. 0 is never part of any
// pattern and is not alphanumeric, so the end of the text acts as a boundary.
struct Text {
    std::string_view s;
    unsigned char at(std::size_t i) const noexcept {
        return i < s.size() ? static_cast<unsigned char>(s[i]) : 0;
    }
    bool digits(std::size_t i, std::size_t n) const noexcept {
        if (i + n > s.size()) return false;
        for (std::size_t k = 0; k < n; ++k) {
            if (!is_digit(at(i + k))) return false;
        }
        return true;
    }
    bool end_ok(std::size_t e) const noexcept { return !is_alnum(at(e)); }
};

// ---------------------------------------------------------------- detectors
// Each returns true and sets `end` when the structural pattern matches at p.

// [0-9]{8}[- ]?[A-Za-z]
bool m_dni(const Text& t, std::size_t p, std::size_t& end) {
    if (!t.digits(p, 8)) return false;
    std::size_t i = p + 8;
    if (in_set(t.at(i), "- ")) ++i;
    if (!is_alpha(t.at(i))) return false;
    end = i + 1;
    return t.end_ok(end);
}

// [XYZxyz][- ]?[0-9]{7}[- ]?[A-Za-z]
bool m_nie(const Text& t, std::size_t p, std::size_t& end) {
    if (!in_set(t.at(p), "XYZxyz")) return false;
    std::size_t i = p + 1;
    if (in_set(t.at(i), "- ")) ++i;
    if (!t.digits(i, 7)) return false;
    i += 7;
    if (in_set(t.at(i), "- ")) ++i;
    if (!is_alpha(t.at(i))) return false;
    end = i + 1;
    return t.end_ok(end);
}

// [ABCDEFGHJNPQRSUVW] (either case) [- ]? [0-9]{7} [0-9A-Ja-j]
bool m_cif(const Text& t, std::size_t p, std::size_t& end) {
    if (!in_set(t.at(p), "ABCDEFGHJNPQRSUVWabcdefghjnpqrsuvw")) return false;
    std::size_t i = p + 1;
    if (in_set(t.at(i), "- ")) ++i;
    if (!t.digits(i, 7)) return false;
    i += 7;
    const unsigned char c = t.at(i);
    if (!(is_digit(c) || (c >= 'A' && c <= 'J') || (c >= 'a' && c <= 'j'))) return false;
    end = i + 1;
    return t.end_ok(end);
}

// [0-9]{2}[ /-]?[0-9]{8}[ /-]?[0-9]{2}
bool m_nss(const Text& t, std::size_t p, std::size_t& end) {
    if (!t.digits(p, 2)) return false;
    std::size_t i = p + 2;
    if (in_set(t.at(i), " /-")) ++i;
    if (!t.digits(i, 8)) return false;
    i += 8;
    if (in_set(t.at(i), " /-")) ++i;
    if (!t.digits(i, 2)) return false;
    end = i + 2;
    return t.end_ok(end);
}

// [Ee][Ss][0-9]{2}(?: ?[0-9]{4}){5}
bool m_iban(const Text& t, std::size_t p, std::size_t& end) {
    if (to_upper(t.at(p)) != 'E' || to_upper(t.at(p + 1)) != 'S') return false;
    if (!t.digits(p + 2, 2)) return false;
    std::size_t i = p + 4;
    for (int g = 0; g < 5; ++g) {
        if (t.at(i) == ' ') ++i;
        if (!t.digits(i, 4)) return false;
        i += 4;
    }
    end = i;
    return t.end_ok(end);
}

// [0-9]{4}([ -])[0-9]{4}\1[0-9]{4}\1[0-9]{4}\1[0-9]{4}
// | [0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{2}[ -]?[0-9]{10}
bool m_ccc(const Text& t, std::size_t p, std::size_t& end) {
    if (!t.digits(p, 4)) return false;
    // Alternative 1: five groups of four with one repeated separator.
    const unsigned char sep = t.at(p + 4);
    if (in_set(sep, " -")) {
        std::size_t i = p + 5;
        bool ok = true;
        for (int g = 0; g < 4 && ok; ++g) {
            if (g > 0) {
                if (t.at(i) != sep) {
                    ok = false;
                    break;
                }
                ++i;
            }
            if (!t.digits(i, 4)) {
                ok = false;
                break;
            }
            i += 4;
        }
        if (ok && t.end_ok(i)) {
            end = i;
            return true;
        }
    }
    // Alternative 2: 4-4-2-10 with optional separators.
    std::size_t i = p + 4;
    if (in_set(t.at(i), " -")) ++i;
    if (!t.digits(i, 4)) return false;
    i += 4;
    if (in_set(t.at(i), " -")) ++i;
    if (!t.digits(i, 2)) return false;
    i += 2;
    if (in_set(t.at(i), " -")) ++i;
    if (!t.digits(i, 10)) return false;
    end = i + 10;
    return t.end_ok(end);
}

// [0-9]{4}([ -])[0-9]{4}\1[0-9]{4}\1[0-9]{4}
// | [0-9]{4}([ -])[0-9]{6}\2[0-9]{5}
// | [0-9]{13,19}
bool m_card(const Text& t, std::size_t p, std::size_t& end) {
    if (!t.digits(p, 4)) return false;
    const unsigned char sep = t.at(p + 4);
    if (in_set(sep, " -")) {
        // 4-4-4-4
        std::size_t i = p + 5;
        if (t.digits(i, 4) && t.at(i + 4) == sep && t.digits(i + 5, 4) && t.at(i + 9) == sep &&
            t.digits(i + 10, 4) && t.end_ok(i + 14)) {
            end = i + 14;
            return true;
        }
        // 4-6-5
        if (t.digits(i, 6) && t.at(i + 6) == sep && t.digits(i + 7, 5) && t.end_ok(i + 12)) {
            end = i + 12;
            return true;
        }
    }
    std::size_t run = 0;
    while (is_digit(t.at(p + run))) ++run;
    if (run >= 13 && run <= 19 && t.end_ok(p + run)) {
        end = p + run;
        return true;
    }
    return false;
}

// Number part of a phone, starting at q.
bool m_phone_number(const Text& t, std::size_t q, std::size_t& end) {
    if (!in_set(t.at(q), "6789")) return false;
    const unsigned char sep = t.at(q + 3);
    if (t.digits(q + 1, 2) && in_set(sep, " .-")) {
        // 3-3-3
        if (t.digits(q + 4, 3) && t.at(q + 7) == sep && t.digits(q + 8, 3) && t.end_ok(q + 11)) {
            end = q + 11;
            return true;
        }
        // 3-2-2-2
        if (t.digits(q + 4, 2) && t.at(q + 6) == sep && t.digits(q + 7, 2) && t.at(q + 9) == sep &&
            t.digits(q + 10, 2) && t.end_ok(q + 12)) {
            end = q + 12;
            return true;
        }
    }
    // 2-3-2-2, the usual way of writing landlines (91 234 56 78)
    const unsigned char sep2 = t.at(q + 2);
    if (is_digit(t.at(q + 1)) && in_set(sep2, " .-") && t.digits(q + 3, 3) && t.at(q + 6) == sep2 &&
        t.digits(q + 7, 2) && t.at(q + 9) == sep2 && t.digits(q + 10, 2) && t.end_ok(q + 12)) {
        end = q + 12;
        return true;
    }
    if (t.digits(q + 1, 8) && t.end_ok(q + 9)) {
        end = q + 9;
        return true;
    }
    return false;
}

// (?:(?:\+|00)34[ -]?)? followed by the number part.
bool m_phone(const Text& t, std::size_t p, std::size_t& end) {
    std::size_t q = p;
    if (t.at(p) == '+' && t.at(p + 1) == '3' && t.at(p + 2) == '4') {
        q = p + 3;
    } else if (t.at(p) == '0' && t.at(p + 1) == '0' && t.at(p + 2) == '3' && t.at(p + 3) == '4') {
        q = p + 4;
    }
    if (q != p) {
        if (in_set(t.at(q), " -")) ++q;
        // Without the prefix the number would have to start at p, which holds
        // '+' or '0', so the prefixed attempt is the only one that can match.
        return m_phone_number(t, q, end);
    }
    return m_phone_number(t, p, end);
}

// [0-9]{4}[ -]?[BCDFGHJKLMNPRSTVWXYZ]{3}
bool m_plate(const Text& t, std::size_t p, std::size_t& end) {
    if (!t.digits(p, 4)) return false;
    std::size_t i = p + 4;
    if (in_set(t.at(i), " -")) ++i;
    for (std::size_t k = 0; k < 3; ++k) {
        if (!in_set(t.at(i + k), "BCDFGHJKLMNPRSTVWXYZ")) return false;
    }
    end = i + 3;
    return t.end_ok(end);
}

// --------------------------------------------------------------- validation

std::string canonical_of(Kind kind, std::string_view raw) {
    std::string out;
    out.reserve(raw.size());
    for (const char ch : raw) {
        const auto c = static_cast<unsigned char>(ch);
        if (kind == EMAIL) {
            out.push_back(static_cast<char>(is_upper(c) ? c - 'A' + 'a' : c));
        } else if (is_alnum(c)) {
            out.push_back(static_cast<char>(to_upper(c)));
        }
    }
    if (kind == PHONE && out.size() > 9) out.erase(0, out.size() - 9);
    return out;
}

bool validate(Kind kind, std::string_view c) {
    switch (kind) {
        case DNI: return valid_dni(c);
        case NIE: return valid_nie(c);
        case CIF: return valid_cif(c);
        case NSS: return valid_nss(c);
        case CCC: return valid_ccc(c);
        case IBAN: return valid_iban_es(c);
        case CARD: return valid_card(c);
        default: return true;  // PHONE, PLATE, EMAIL: format only
    }
}

using Matcher = bool (*)(const Text&, std::size_t, std::size_t&);

struct Detector {
    Kind kind;
    Matcher match;
};

// Only these detectors can match at a position, given its first byte.
struct Candidates {
    const Detector* first;
    std::size_t count;
};

Candidates candidates_for(unsigned char c) noexcept {
    static const Detector digit[] = {{CCC, m_ccc}, {CARD, m_card},   {NSS, m_nss},
                                     {DNI, m_dni}, {PHONE, m_phone}, {PLATE, m_plate}};
    static const Detector plus[] = {{PHONE, m_phone}};
    static const Detector letter_e[] = {{IBAN, m_iban}, {CIF, m_cif}};
    static const Detector letter_xyz[] = {{NIE, m_nie}};
    static const Detector letter[] = {{CIF, m_cif}};
    if (is_digit(c)) return {digit, 6};
    if (c == '+') return {plus, 1};
    if (!is_alpha(c)) return {nullptr, 0};
    const unsigned char u = to_upper(c);
    if (u == 'E') return {letter_e, 2};
    if (u >= 'X') return {letter_xyz, 1};
    return {letter, 1};
}

// One pass over the text. Each detector keeps the position where it may
// resume, so the result is the same as running them one after another.
void run_detectors(const Text& t, std::uint32_t mask, std::vector<Span>& out) {
    const std::size_t n = t.s.size();
    std::size_t resume[KIND_COUNT] = {};
    bool after_alnum = false;
    for (std::size_t p = 0; p < n; ++p) {
        const unsigned char c = t.at(p);
        const bool can_start = !after_alnum;
        after_alnum = is_alnum(c);
        if (!can_start) continue;
        const Candidates cand = candidates_for(c);
        for (std::size_t i = 0; i < cand.count; ++i) {
            const Detector& d = cand.first[i];
            if (p < resume[d.kind] || (mask & (1u << d.kind)) == 0) continue;
            std::size_t end = 0;
            if (!d.match(t, p, end)) continue;
            resume[d.kind] = end;
            std::string canon = canonical_of(d.kind, t.s.substr(p, end - p));
            if (validate(d.kind, canon)) out.push_back(Span{p, end, d.kind, std::move(canon)});
        }
    }
}

inline bool email_char(unsigned char c) noexcept { return is_alnum(c) || in_set(c, "._%+@-"); }

// Maximal runs of [A-Za-z0-9._%+@-], trailing dots removed, then a full
// match against local@label(.label)*.tld with tld = [A-Za-z]{2,}.
bool email_ok(std::string_view r) {
    const std::size_t at = r.find('@');
    if (at == std::string_view::npos || at == 0) return false;
    if (r.find('@', at + 1) != std::string_view::npos) return false;
    const std::string_view domain = r.substr(at + 1);
    std::size_t labels = 0;
    std::size_t start = 0;
    while (true) {
        const std::size_t dot = domain.find('.', start);
        const std::string_view label =
            domain.substr(start, dot == std::string_view::npos ? std::string_view::npos : dot - start);
        if (label.empty()) return false;
        for (const char ch : label) {
            const auto c = static_cast<unsigned char>(ch);
            if (!(is_alnum(c) || c == '-')) return false;
        }
        ++labels;
        if (dot == std::string_view::npos) {
            if (labels < 2 || label.size() < 2) return false;
            for (const char ch : label) {
                if (!is_alpha(static_cast<unsigned char>(ch))) return false;
            }
            return true;
        }
        start = dot + 1;
    }
}

void run_email(const Text& t, std::vector<Span>& out) {
    const std::size_t n = t.s.size();
    std::size_t p = 0;
    while (p < n) {
        if (!email_char(t.at(p))) {
            ++p;
            continue;
        }
        std::size_t e = p;
        while (e < n && email_char(t.at(e))) ++e;
        std::size_t stripped = e;
        while (stripped > p && t.at(stripped - 1) == '.') --stripped;
        const std::string_view r = t.s.substr(p, stripped - p);
        if (!r.empty() && email_ok(r)) out.push_back(Span{p, stripped, EMAIL, canonical_of(EMAIL, r)});
        p = e;
    }
}

const char DNI_LETTERS[] = "TRWAGMYFPDXBNJZSQVHLCKE";

bool all_digits(std::string_view s) noexcept {
    return std::all_of(s.begin(), s.end(), [](char c) { return is_digit(static_cast<unsigned char>(c)); });
}

std::uint64_t to_u64(std::string_view s) noexcept {
    std::uint64_t v = 0;
    for (const char c : s) v = v * 10 + static_cast<std::uint64_t>(c - '0');
    return v;
}

int ccc_digit(std::string_view ten) noexcept {
    static const int w[10] = {1, 2, 4, 8, 5, 10, 9, 7, 3, 6};
    int sum = 0;
    for (int i = 0; i < 10; ++i) sum += (ten[static_cast<std::size_t>(i)] - '0') * w[i];
    const int r = sum % 11;
    return r < 2 ? r : 11 - r;
}

}  // namespace

const char* kind_name(Kind kind) noexcept {
    static const char* names[KIND_COUNT] = {"IBAN", "CCC", "CARD", "NSS", "NIE",
                                            "CIF", "DNI", "PHONE", "PLATE", "EMAIL"};
    return kind < KIND_COUNT ? names[kind] : "?";
}

bool valid_dni(std::string_view c) noexcept {
    if (c.size() != 9 || !all_digits(c.substr(0, 8))) return false;
    return c[8] == DNI_LETTERS[to_u64(c.substr(0, 8)) % 23];
}

bool valid_nie(std::string_view c) noexcept {
    if (c.size() != 9) return false;
    const char* pos = nullptr;
    switch (c[0]) {
        case 'X': pos = "0"; break;
        case 'Y': pos = "1"; break;
        case 'Z': pos = "2"; break;
        default: return false;
    }
    if (!all_digits(c.substr(1, 7))) return false;
    const std::uint64_t n = static_cast<std::uint64_t>(pos[0] - '0') * 10000000u + to_u64(c.substr(1, 7));
    return c[8] == DNI_LETTERS[n % 23];
}

bool valid_cif(std::string_view c) noexcept {
    if (c.size() != 9 || !in_set(static_cast<unsigned char>(c[0]), "ABCDEFGHJNPQRSUVW")) return false;
    if (!all_digits(c.substr(1, 7))) return false;
    int sum = 0;
    for (std::size_t i = 0; i < 7; ++i) {
        const int d = c[1 + i] - '0';
        if (i % 2 == 0) {
            const int dd = d * 2;
            sum += dd / 10 + dd % 10;
        } else {
            sum += d;
        }
    }
    const int check = (10 - sum % 10) % 10;
    return c[8] == static_cast<char>('0' + check) || c[8] == "JABCDEFGHI"[check];
}

bool valid_nss(std::string_view c) noexcept {
    if (c.size() != 12 || !all_digits(c)) return false;
    const std::uint64_t province = to_u64(c.substr(0, 2));
    const std::uint64_t number = to_u64(c.substr(2, 8));
    const std::uint64_t control = to_u64(c.substr(10, 2));
    const std::uint64_t base = number < 10000000u ? province * 10000000u + number : to_u64(c.substr(0, 10));
    return base % 97 == control;
}

bool valid_ccc(std::string_view c) noexcept {
    if (c.size() != 20 || !all_digits(c)) return false;
    const std::string first = std::string("00") + std::string(c.substr(0, 8));
    return c[8] - '0' == ccc_digit(first) && c[9] - '0' == ccc_digit(c.substr(10, 10));
}

bool valid_iban_es(std::string_view c) noexcept {
    if (c.size() != 24 || c[0] != 'E' || c[1] != 'S' || !all_digits(c.substr(2))) return false;
    // Move "ES" + check digits to the end, E=14, S=28, then mod 97 == 1.
    const std::string digits = std::string(c.substr(4)) + "1428" + std::string(c.substr(2, 2));
    unsigned rem = 0;
    for (const char d : digits) rem = (rem * 10 + static_cast<unsigned>(d - '0')) % 97;
    return rem == 1 && valid_ccc(c.substr(4));
}

bool valid_card(std::string_view c) noexcept {
    if (c.size() < 13 || c.size() > 19 || !all_digits(c)) return false;
    if (c[0] < '2' || c[0] > '6') return false;
    int sum = 0;
    bool dbl = false;
    for (std::size_t i = c.size(); i-- > 0;) {
        int d = c[i] - '0';
        if (dbl) {
            d *= 2;
            if (d > 9) d -= 9;
        }
        sum += d;
        dbl = !dbl;
    }
    return sum % 10 == 0;
}

std::vector<Span> scan(std::string_view text, std::uint32_t mask) {
    const Text t{text};
    std::vector<Span> found;
    // Every kind needs a digit except EMAIL, which needs '@'.
    const bool any_digit =
        std::any_of(text.begin(), text.end(), [](char ch) { return is_digit(static_cast<unsigned char>(ch)); });
    if (any_digit) run_detectors(t, mask, found);
    if ((mask & (1u << EMAIL)) && text.find('@') != std::string_view::npos) run_email(t, found);
    if (found.size() < 2) return found;

    std::sort(found.begin(), found.end(), [](const Span& a, const Span& b) {
        if (a.start != b.start) return a.start < b.start;
        const std::size_t la = a.end - a.start;
        const std::size_t lb = b.end - b.start;
        if (la != lb) return la > lb;
        return a.kind < b.kind;
    });
    std::vector<Span> out;
    out.reserve(found.size());
    std::size_t last_end = 0;
    for (auto& s : found) {
        if (out.empty() || s.start >= last_end) {
            last_end = s.end;
            out.push_back(std::move(s));
        }
    }
    return out;
}

}  // namespace spii
