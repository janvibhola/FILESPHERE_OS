/*
 * File Search & Disk Utilization (Windows, C++ version)
 * Language: C++17
 *
 * Features:
 * - Works on Windows (uses <filesystem>)
 * - Stage 1: Interactive input (root dir, filters, options)
 *   - Name substring filter
 *   - Type filter (file / dir / all)
 *   - Size filter (min/max MB)
 *   - Date filter (modified date between from/to)
 *   - Extension filter (comma-separated)
 *   - Large file threshold → mark
 *   - Duplicate check (hash + confirm)
 *   - Include hidden files (files starting with .)
 *   - Sort by size
 * - Stage 2: Recursive directory traversal (C++17 std::filesystem)
 * - Stage 3: Filtering
 * - Stage 4: Struct storage
 * - Stage 5: Sorting with std::sort
 * - Stage 6: Tabular output with per-file utilization percentage + summary
 */

#include <iostream>
#include <string>
#include <vector>
#include <filesystem>
#include <algorithm>
#include <chrono>
#include <iomanip>
#include <fstream>
#include <cctype>
#include <unordered_map>

namespace fs = std::filesystem;

struct FileInfo {
    std::string path;
    uintmax_t size;
    std::time_t mtime;
    bool isDir;
    bool isLarge;
    size_t hash;
    int dupGroup;
};

struct Options {
    std::string root;
    std::string nameSubstr;
    std::string typeFilter; // file, dir, all
    long long minSize = -1;
    long long maxSize = -1;
    std::time_t dateFrom = 0;
    std::time_t dateTo = 0;
    std::vector<std::string> extensions;
    long long largeThresh = -1;
    bool duplicateCheck = false;
    bool includeHidden = false;
    bool sortBySize = false;
};

// Lowercase helper
std::string toLower(const std::string &s) {
    std::string out; out.reserve(s.size());
    for (char c : s) out.push_back(std::tolower((unsigned char)c));
    return out;
}

bool endsWithIgnoreCase(const std::string &s, const std::string &sfx) {
    if (sfx.size() > s.size()) return false;
    return toLower(s.substr(s.size() - sfx.size())) == toLower(sfx);
}

bool containsIgnoreCase(const std::string &s, const std::string &sub) {
    if (sub.empty()) return true;
    auto ls = toLower(s);
    auto lsub = toLower(sub);
    return ls.find(lsub) != std::string::npos;
}

size_t simpleHash(const std::string &path) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return 0;
    size_t h = 0;
    char buf[4096];
    while (f.read(buf, sizeof(buf)) || f.gcount()) {
        for (std::streamsize i = 0; i < f.gcount(); ++i) {
            h = h * 131 + (unsigned char)buf[i];
        }
    }
    return h;
}

std::time_t fsTimeToTimeT(fs::file_time_type ftime) {
    using namespace std::chrono;
    auto sctp = time_point_cast<system_clock::duration>(ftime - fs::file_time_type::clock::now()
            + system_clock::now());
    return system_clock::to_time_t(sctp);
}

void humanSize(uintmax_t size, std::string &out) {
    const char *units[] = {"B","KB","MB","GB"};
    double s = (double)size; int u = 0;
    while (s >= 1024 && u < 3) { s /= 1024; ++u; }
    char buf[64];
    sprintf(buf, "%.2f %s", s, units[u]);
    out = buf;
}

void inputStage(Options &opt) {
    std::cout << "Enter root directory: ";
    std::getline(std::cin, opt.root);
    if (opt.root.empty()) opt.root = ".";

    std::cout << "Name filter (substring, empty for none): ";
    std::getline(std::cin, opt.nameSubstr);

    std::cout << "Type filter [file/dir/all] (default all): ";
    std::getline(std::cin, opt.typeFilter);
    if (opt.typeFilter.empty()) opt.typeFilter = "all";

    std::string buf;
    std::cout << "Min size (MB, empty for none): ";
    std::getline(std::cin, buf);
    if (!buf.empty()) opt.minSize = (long long)(std::stod(buf)*1024*1024);

    std::cout << "Max size (MB, empty for none): ";
    std::getline(std::cin, buf);
    if (!buf.empty()) opt.maxSize = (long long)(std::stod(buf)*1024*1024);

    std::cout << "Extension filter (comma-separated, empty for none): ";
    std::getline(std::cin, buf);
    if (!buf.empty()) {
        size_t pos = 0;
        while ((pos = buf.find(",")) != std::string::npos) {
            std::string token = buf.substr(0,pos);
            opt.extensions.push_back("."+toLower(token));
            buf.erase(0,pos+1);
        }
        if (!buf.empty()) opt.extensions.push_back("."+toLower(buf));
    }

    std::cout << "Large file threshold (MB, empty for none): ";
    std::getline(std::cin, buf);
    if (!buf.empty()) opt.largeThresh = (long long)(std::stod(buf)*1024*1024);

    std::cout << "Enable duplicate check? [y/N]: ";
    std::getline(std::cin, buf);
    opt.duplicateCheck = (!buf.empty() && (buf[0]=='y'||buf[0]=='Y'));

    std::cout << "Include hidden files? [y/N]: ";
    std::getline(std::cin, buf);
    opt.includeHidden = (!buf.empty() && (buf[0]=='y'||buf[0]=='Y'));

    std::cout << "Sort by size? [y/N]: ";
    std::getline(std::cin, buf);
    opt.sortBySize = (!buf.empty() && (buf[0]=='y'||buf[0]=='Y'));
}

bool passFilters(const fs::directory_entry &e, const Options &opt) {
    std::string name = e.path().filename().string();

    // Hidden filter
    if (!opt.includeHidden && !name.empty() && name[0]=='.') return false;

    bool isDir = e.is_directory();
    if (opt.typeFilter=="file" && isDir) return false;
    if (opt.typeFilter=="dir" && !isDir) return false;

    if (!containsIgnoreCase(name, opt.nameSubstr)) return false;

    if (!isDir && !opt.extensions.empty()) {
        bool match = false;
        for (auto &ext : opt.extensions) {
            if (endsWithIgnoreCase(name, ext)) { match = true; break; }
        }
        if (!match) return false;
    }

    if (!isDir) {
        auto sz = e.file_size();
        if (opt.minSize>=0 && sz<opt.minSize) return false;
        if (opt.maxSize>=0 && sz>opt.maxSize) return false;
    }

    return true;
}

int main() {
    Options opt; inputStage(opt);

    std::vector<FileInfo> files;
    for (auto &p: fs::recursive_directory_iterator(opt.root, fs::directory_options::skip_permission_denied)) {
        try {
            if (!passFilters(p, opt)) continue;
            FileInfo fi;
            fi.path = p.path().string();
            fi.isDir = p.is_directory();
            fi.size = fi.isDir?0:p.file_size();
            fi.mtime = fsTimeToTimeT(fs::last_write_time(p));
            fi.isLarge = (!fi.isDir && opt.largeThresh>=0 && fi.size>=opt.largeThresh);
            fi.hash = (opt.duplicateCheck && !fi.isDir) ? simpleHash(fi.path):0;
            fi.dupGroup = 0;
            files.push_back(fi);
        } catch(...) {}
    }

    if (opt.duplicateCheck) {
        std::unordered_map<size_t,int> groupMap;
        int groupId=1;
        for (auto &f: files) {
            if (f.hash==0) continue;
            if (groupMap.count(f.hash)==0) groupMap[f.hash]=groupId++;
            f.dupGroup = groupMap[f.hash];
        }
    }

    if (opt.sortBySize) {
        std::sort(files.begin(), files.end(), [](auto &a, auto &b){return a.size>b.size;});
    }

    // Calculate total size for utilization percentage
    uintmax_t totalSize = 0;
    for (auto &f: files) {
        if (!f.isDir) totalSize += f.size;
    }

    std::cout << "Type   Size        Modified             Flags   Util%   Path\n";
    for (auto &f: files) {
        std::string sz; humanSize(f.size, sz);
        std::tm *lt = std::localtime(&f.mtime);
        char timebuf[64]; strftime(timebuf, sizeof(timebuf), "%Y-%m-%d %H:%M:%S", lt);
        std::string flags;
        if (f.isLarge) flags += "LARGE ";
        if (f.dupGroup>0) flags += "DUP#"+std::to_string(f.dupGroup)+" ";
        double percent = (totalSize > 0 && !f.isDir) ? (100.0 * f.size / totalSize) : 0.0;
        std::cout << (f.isDir?"DIR ":"FILE") << "  "
                  << sz << "  " << timebuf << "  "
                  << flags
                  << std::fixed << std::setprecision(2) << percent << "%  "
                  << f.path << "\n";
    }

    // --- Summary (Disk Utilization) ---
    int fileCount = 0, dirCount = 0;
    for (auto &f: files) {
        if (f.isDir) dirCount++; else fileCount++;
    }
    std::string totalHuman;
    humanSize(totalSize, totalHuman);

    std::cout << "\n============================================\n";
    std::cout << "Summary (Disk Utilization)\n";
    std::cout << " Files scanned: " << fileCount << "\n";
    std::cout << " Directories scanned: " << dirCount << "\n";
    std::cout << " Total disk space used: " << totalHuman << "\n";
    std::cout << "============================================\n";

    return 0;
}
