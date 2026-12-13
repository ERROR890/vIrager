// Loader for ports that load the DLLs of a mods folder by themselves and call nothing in
// them (record.py --mods-dir copies this file there for the run, then removes it).
//
// DllMain starts one thread, which runs once the loader lock is released, like ScriptHook
// VI's own proxy loader: it loads virage_boot.dll, then shvi_core.dll, from the run's
// ScriptHook folder (BENCHMARK_SHVI_ROOT\shvi), and calls shvi_core_start. ScriptHook then
// finds the title itself, in this process or in the runner that maps it. virage_boot.dll
// patches the title from its own load-time thread (BENCHMARK_BOOT_FALLBACK=1).
#include <windows.h>

#include <cstdio>
#include <string>

namespace {

DWORD WINAPI load(void*) {
    wchar_t root[32768];
    const DWORD length = GetEnvironmentVariableW(L"BENCHMARK_SHVI_ROOT", root, 32768);
    if (length == 0 || length >= 32768) {
        std::fprintf(stderr, "virage_loader: BENCHMARK_SHVI_ROOT is not set; nothing loaded\n");
        return 1;
    }
    const std::wstring shvi = std::wstring(root, length) + L"\\shvi\\";
    if (!LoadLibraryW((shvi + L"virage_boot.dll").c_str())) {
        std::fprintf(stderr, "virage_loader: virage_boot.dll not loaded (error %lu)\n", GetLastError());
    }
    HMODULE core = LoadLibraryW((shvi + L"shvi_core.dll").c_str());
    if (!core) {
        std::fprintf(stderr, "virage_loader: shvi_core.dll not loaded (error %lu)\n", GetLastError());
        return 1;
    }
    using Start = int (*)();
    const auto start = reinterpret_cast<Start>(GetProcAddress(core, "shvi_core_start"));
    if (!start) {
        std::fprintf(stderr, "virage_loader: shvi_core_start missing\n");
        return 1;
    }
    std::fprintf(stderr, "virage_loader: ScriptHook VI started (%d)\n", start());
    return 0;
}

}  // namespace

BOOL WINAPI DllMain(HINSTANCE, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        if (HANDLE thread = CreateThread(nullptr, 0, load, nullptr, 0, nullptr)) CloseHandle(thread);
    }
    return TRUE;
}
