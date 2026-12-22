// Native tests for the scanner, run in CI under AddressSanitizer and
// UndefinedBehaviorSanitizer. The Python test suite covers the same rules in
// more depth; these make sure the C++ code is exercised without Python.
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

#include "scanner.hpp"

namespace {

int failures = 0;

void check(bool ok, const char* what, const std::string& detail = "") {
    if (!ok) {
        std::fprintf(stderr, "FAIL: %s %s\n", what, detail.c_str());
        ++failures;
    }
}

std::string describe(const std::vector<spii::Span>& spans) {
    std::string out;
    for (const auto& s : spans) {
        out += std::string(spii::kind_name(s.kind)) + ":" + s.canonical + "@" + std::to_string(s.start) + "-" +
               std::to_string(s.end) + " ";
    }
    return out;
}

void expect(const std::string& text, const std::string& want) {
    const std::string got = describe(spii::scan(text));
    check(got == want, text.c_str(), "got [" + got + "] want [" + want + "]");
}

}  // namespace

int main() {
    // Validators.
    check(spii::valid_dni("12345678Z"), "dni valid");
    check(!spii::valid_dni("12345678A"), "dni wrong letter");
    check(!spii::valid_dni("1234567Z"), "dni short");
    check(spii::valid_nie("X1234567L"), "nie valid");
    check(!spii::valid_nie("W1234567L"), "nie prefix");
    check(spii::valid_cif("B12345674") && spii::valid_cif("B1234567D"), "cif valid");
    check(!spii::valid_cif("B12345675"), "cif wrong control");
    check(spii::valid_nss("281234567840"), "nss valid");
    check(!spii::valid_nss("281234567841"), "nss wrong control");
    check(spii::valid_ccc("21000418450200051332"), "ccc valid");
    check(spii::valid_iban_es("ES9121000418450200051332"), "iban valid");
    check(!spii::valid_iban_es("ES9221000418450200051332"), "iban wrong check");
    check(spii::valid_card("4111111111111111"), "card valid");
    check(!spii::valid_card("1111111111111117"), "card issuer digit");

    // Scanning (byte offsets).
    expect("DNI 12345678Z.", "DNI:12345678Z@4-13 ");
    expect("12345678Z1", "");
    expect("x-1234567-l", "NIE:X1234567L@0-11 ");
    expect("IBAN ES91 2100 0418 4502 0005 1332", "IBAN:ES9121000418450200051332@5-34 ");
    expect("+34 612 345 678", "PHONE:612345678@0-15 ");
    expect("912.34.56.78", "PHONE:912345678@0-12 ");
    expect("91 234 56 78", "PHONE:912345678@0-12 ");
    expect("1234 BCD", "PLATE:1234BCD@0-8 ");
    expect("Ana.Lopez@Example.COM.", "EMAIL:ana.lopez@example.com@0-21 ");
    expect("12345678Z@example.com", "EMAIL:12345678z@example.com@0-21 ");
    expect("4111 1111 1111 1111", "CARD:4111111111111111@0-19 ");
    expect("28/12345678/40", "NSS:281234567840@0-14 ");
    expect("\xc3\xb1 12345678Z", "DNI:12345678Z@3-12 ");
    expect("", "");

    // Mask.
    const auto phone_only = spii::scan("12345678Z 612345678", 1u << spii::PHONE);
    check(phone_only.size() == 1 && phone_only[0].kind == spii::PHONE, "mask");

    // Inputs that end in the middle of every pattern must not read past the end.
    const std::string full = "ES91 2100 0418 4502 0005 1332 4111 1111 1111 1111 +34 612 345 678 a@b.co";
    for (std::size_t n = 0; n <= full.size(); ++n) {
        const std::string cut = full.substr(0, n);
        for (const auto& s : spii::scan(cut)) check(s.end <= cut.size(), "bounds");
    }

    if (failures != 0) {
        std::fprintf(stderr, "%d failure(s)\n", failures);
        return EXIT_FAILURE;
    }
    std::puts("all native tests passed");
    return EXIT_SUCCESS;
}
