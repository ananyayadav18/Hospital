// json_lite.hpp — a tiny, dependency-free JSON reader/writer.
// Supports exactly what this project needs: objects, arrays, strings,
// numbers, booleans and null. Not a general-purpose JSON library.
#pragma once
#include <string>
#include <vector>
#include <map>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <cctype>

namespace jsonlite {

class Json {
public:
    enum class Type { Null, Bool, Number, String, Array, Object };

    Type type = Type::Null;
    bool boolVal = false;
    double numVal = 0;
    std::string strVal;
    std::vector<Json> arrVal;
    std::map<std::string, Json> objVal;

    Json() = default;
    Json(double d) : type(Type::Number), numVal(d) {}
    Json(int i) : type(Type::Number), numVal(i) {}
    Json(bool b) : type(Type::Bool), boolVal(b) {}
    Json(const std::string& s) : type(Type::String), strVal(s) {}
    Json(const char* s) : type(Type::String), strVal(s) {}

    static Json makeArray() { Json j; j.type = Type::Array; return j; }
    static Json makeObject() { Json j; j.type = Type::Object; return j; }

    bool isNull() const { return type == Type::Null; }

    // --- object helpers ---
    Json& operator[](const std::string& key) {
        type = Type::Object;
        return objVal[key];
    }
    bool has(const std::string& key) const {
        return type == Type::Object && objVal.count(key) > 0;
    }
    const Json& at(const std::string& key) const { return objVal.at(key); }

    int asInt(int def = 0) const { return type == Type::Number ? (int)numVal : def; }
    double asDouble(double def = 0) const { return type == Type::Number ? numVal : def; }
    std::string asString(const std::string& def = "") const { return type == Type::String ? strVal : def; }
    bool asBool(bool def = false) const { return type == Type::Bool ? boolVal : def; }

    void push(const Json& v) { type = Type::Array; arrVal.push_back(v); }

    // --- serialize ---
    std::string dump(int indent = 0) const {
        std::ostringstream os;
        write(os, indent, 0);
        return os.str();
    }

private:
    static void writeIndent(std::ostringstream& os, int indent, int depth) {
        if (indent > 0) { os << "\n"; for (int i = 0; i < indent * depth; i++) os << ' '; }
    }
    static void writeString(std::ostringstream& os, const std::string& s) {
        os << '"';
        for (char c : s) {
            switch (c) {
                case '"': os << "\\\""; break;
                case '\\': os << "\\\\"; break;
                case '\n': os << "\\n"; break;
                case '\t': os << "\\t"; break;
                default: os << c;
            }
        }
        os << '"';
    }
    void write(std::ostringstream& os, int indent, int depth) const {
        switch (type) {
            case Type::Null: os << "null"; break;
            case Type::Bool: os << (boolVal ? "true" : "false"); break;
            case Type::Number: {
                if (numVal == (long long)numVal) os << (long long)numVal;
                else os << numVal;
                break;
            }
            case Type::String: writeString(os, strVal); break;
            case Type::Array: {
                os << "[";
                for (size_t i = 0; i < arrVal.size(); i++) {
                    writeIndent(os, indent, depth + 1);
                    arrVal[i].write(os, indent, depth + 1);
                    if (i + 1 < arrVal.size()) os << ",";
                }
                if (!arrVal.empty()) writeIndent(os, indent, depth);
                os << "]";
                break;
            }
            case Type::Object: {
                os << "{";
                size_t i = 0;
                for (auto& kv : objVal) {
                    writeIndent(os, indent, depth + 1);
                    writeString(os, kv.first);
                    os << ":";
                    if (indent > 0) os << " ";
                    kv.second.write(os, indent, depth + 1);
                    if (++i < objVal.size()) os << ",";
                }
                if (!objVal.empty()) writeIndent(os, indent, depth);
                os << "}";
                break;
            }
        }
    }
};

// --- parser ---
class Parser {
public:
    explicit Parser(const std::string& s) : src(s), pos(0) {}

    Json parse() {
        skipWs();
        Json v = parseValue();
        return v;
    }

private:
    const std::string& src;
    size_t pos;

    void skipWs() { while (pos < src.size() && std::isspace((unsigned char)src[pos])) pos++; }
    char peek() { return pos < src.size() ? src[pos] : '\0'; }
    char next() { return pos < src.size() ? src[pos++] : '\0'; }

    Json parseValue() {
        skipWs();
        char c = peek();
        if (c == '{') return parseObject();
        if (c == '[') return parseArray();
        if (c == '"') return Json(parseString());
        if (c == 't' || c == 'f') return parseBool();
        if (c == 'n') { pos += 4; return Json(); }
        return parseNumber();
    }

    Json parseObject() {
        Json obj = Json::makeObject();
        next(); // {
        skipWs();
        if (peek() == '}') { next(); return obj; }
        while (true) {
            skipWs();
            std::string key = parseString();
            skipWs();
            next(); // :
            Json val = parseValue();
            obj.objVal[key] = val;
            skipWs();
            if (peek() == ',') { next(); continue; }
            if (peek() == '}') { next(); break; }
            throw std::runtime_error("json_lite: malformed object");
        }
        return obj;
    }

    Json parseArray() {
        Json arr = Json::makeArray();
        next(); // [
        skipWs();
        if (peek() == ']') { next(); return arr; }
        while (true) {
            Json val = parseValue();
            arr.arrVal.push_back(val);
            skipWs();
            if (peek() == ',') { next(); continue; }
            if (peek() == ']') { next(); break; }
            throw std::runtime_error("json_lite: malformed array");
        }
        return arr;
    }

    std::string parseString() {
        skipWs();
        std::string out;
        next(); // opening quote
        while (pos < src.size() && src[pos] != '"') {
            char c = src[pos++];
            if (c == '\\' && pos < src.size()) {
                char esc = src[pos++];
                switch (esc) {
                    case 'n': out += '\n'; break;
                    case 't': out += '\t'; break;
                    case '"': out += '"'; break;
                    case '\\': out += '\\'; break;
                    case '/': out += '/'; break;
                    default: out += esc;
                }
            } else {
                out += c;
            }
        }
        next(); // closing quote
        return out;
    }

    Json parseBool() {
        if (src.compare(pos, 4, "true") == 0) { pos += 4; return Json(true); }
        pos += 5;
        return Json(false);
    }

    Json parseNumber() {
        size_t start = pos;
        if (peek() == '-') next();
        while (pos < src.size() && (std::isdigit((unsigned char)src[pos]) || src[pos] == '.' || src[pos] == 'e' || src[pos] == 'E' || src[pos] == '+' || src[pos] == '-'))
            pos++;
        double d = std::stod(src.substr(start, pos - start));
        return Json(d);
    }
};

inline Json parse(const std::string& s) { return Parser(s).parse(); }

// read all of stdin into a string
inline std::string readAll(std::istream& in) {
    std::ostringstream ss;
    ss << in.rdbuf();
    return ss.str();
}

} // namespace jsonlite
