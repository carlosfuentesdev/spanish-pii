// Python bindings for the scanner (module spanish_pii._core).
//
// Offsets returned to Python are code-point offsets into the original str,
// so they can be used for slicing directly.
#include <Python.h>
#include <pybind11/pybind11.h>

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "scanner.hpp"

namespace py = pybind11;

namespace {

// UTF-8 view of a Python str. For ASCII strings CPython returns its own
// buffer, so there is no copy. Lone surrogates cannot be encoded strictly;
// they are encoded with "surrogatepass" so offsets still line up.
struct Utf8 {
    std::string_view view;
    bool ascii = true;
    std::string storage;
};

void to_utf8(PyObject* obj, Utf8& out) {
    if (!PyUnicode_Check(obj)) throw py::type_error("expected str");
    out.ascii = PyUnicode_IS_ASCII(obj) != 0;
    Py_ssize_t size = 0;
    const char* data = PyUnicode_AsUTF8AndSize(obj, &size);
    if (data != nullptr) {
        out.view = std::string_view(data, static_cast<std::size_t>(size));
        return;
    }
    PyErr_Clear();
    PyObject* bytes = PyUnicode_AsEncodedString(obj, "utf-8", "surrogatepass");
    if (bytes == nullptr) throw py::error_already_set();
    out.storage.assign(PyBytes_AS_STRING(bytes), static_cast<std::size_t>(PyBytes_GET_SIZE(bytes)));
    Py_DECREF(bytes);
    out.view = out.storage;
}

py::list to_python(const Utf8& text, const std::vector<spii::Span>& spans) {
    py::list result;
    if (spans.empty()) return result;
    // Byte offset -> code-point offset. Spans are sorted and disjoint, so one
    // forward walk over the bytes converts every offset.
    std::size_t byte = 0;
    std::size_t cp = 0;
    auto advance_to = [&](std::size_t target) {
        if (text.ascii) return target;
        while (byte < target) {
            const auto c = static_cast<unsigned char>(text.view[byte]);
            if ((c & 0xC0) != 0x80) ++cp;
            ++byte;
        }
        return cp;
    };
    for (const auto& s : spans) {
        const std::size_t start = advance_to(s.start);
        const std::size_t end = advance_to(s.end);
        result.append(py::make_tuple(start, end, static_cast<int>(s.kind), s.canonical));
    }
    return result;
}

py::list scan(py::handle text, std::uint32_t mask) {
    Utf8 u;
    to_utf8(text.ptr(), u);
    return to_python(u, spii::scan(u.view, mask));
}

// Scans every item of an iterable of str or None. Returns (index, matches)
// only for the items that contain at least one match.
py::list scan_many(py::iterable items, std::uint32_t mask) {
    py::list result;
    std::size_t index = 0;
    Utf8 u;
    for (py::handle item : items) {
        if (!item.is_none()) {
            u.storage.clear();
            to_utf8(item.ptr(), u);
            const auto spans = spii::scan(u.view, mask);
            if (!spans.empty()) result.append(py::make_tuple(index, to_python(u, spans)));
        }
        ++index;
    }
    return result;
}

}  // namespace

PYBIND11_MODULE(_core, m) {
    m.doc() = "C++ scanner for Spanish personal identifiers.";
    m.attr("ALL_KINDS") = spii::ALL_KINDS;
    py::list names;
    for (int k = 0; k < spii::KIND_COUNT; ++k) names.append(spii::kind_name(static_cast<spii::Kind>(k)));
    m.attr("KIND_NAMES") = py::tuple(names);
    m.def("scan", &scan, py::arg("text"), py::arg("mask") = spii::ALL_KINDS,
          "Return (start, end, kind, canonical) tuples for one string.");
    m.def("scan_many", &scan_many, py::arg("items"), py::arg("mask") = spii::ALL_KINDS,
          "Return (index, matches) for every item of an iterable that has matches.");
}
