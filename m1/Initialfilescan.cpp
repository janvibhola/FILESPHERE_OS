#include <iostream>
#include <fstream>
#include <filesystem>
#include <chrono>
#include <iomanip>
#include <sys/stat.h>
#include <ctime>

namespace fs = std::filesystem;
using namespace std;

// Convert fs::file_time_type → readable string
string format_time(const fs::file_time_type& ftime) {
    auto sctp = chrono::time_point_cast<chrono::system_clock::duration>(
        ftime - fs::file_time_type::clock::now() + chrono::system_clock::now()
    );
    time_t cftime = chrono::system_clock::to_time_t(sctp);
    char buffer[20];
    strftime(buffer, sizeof(buffer), "%Y-%m-%d %H:%M:%S", localtime(&cftime));
    return buffer;
}

// Convert time_t → readable string
string format_time_t(time_t t) {
    char buffer[20];
    strftime(buffer, sizeof(buffer), "%Y-%m-%d %H:%M:%S", localtime(&t));
    return buffer;
}

int main(int argc, char* argv[]) {
    if (argc < 2) {
        cerr << "Usage: Initialfilescan.exe <folder_path>\n";
        return 1;
    }

    string root_path = argv[1];
    ofstream csv("files_metadata.csv");
    csv << "Name,Path,Type,Size,Created,Modified,Extension\n";

    for (auto& entry : fs::recursive_directory_iterator(root_path, fs::directory_options::skip_permission_denied)) {
        try {
            string name = entry.path().filename().string();
            string path = entry.path().string();
            string type = fs::is_directory(entry) ? "Folder" : "File";
            string ext  = entry.path().extension().string();
            uintmax_t size = fs::is_regular_file(entry) ? fs::file_size(entry) : 0;

            // Created time
            struct stat info;
            string created = "N/A";
            if (stat(path.c_str(), &info) == 0) {
                created = format_time_t(info.st_ctime);
            }

            // Modified time
            string modified = format_time(fs::last_write_time(entry));

            csv << "\"" << name << "\","
                << "\"" << path << "\","
                << type << ","
                << size << ","
                << "\"" << created << "\","
                << "\"" << modified << "\","
                << "\"" << ext << "\"\n";

        } catch (fs::filesystem_error& e) {
            cerr << "Skipping: " << e.path1() << " (" << e.what() << ")\n";
            continue;
        }
    }

    csv.close();
    cout << "Scan complete! Metadata saved to files_metadata.csv\n";
    return 0;
}
