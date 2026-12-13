// Host DLL that starts the game straight into the world, with no save.
//
// Victory and Kelvaroq load each DLL in their LOAD_DLLS list and call
// `victory_on_title_mapped` or `kelvaroq_on_title_mapped` once the title is mapped, before any of its code runs. Everything here is a change
// in memory: the exe on disk is never touched, no key is pressed, no save is written.
// Addresses are RVAs in game_scarlett_master.exe 1.0.2.1; each change first checks the
// bytes it replaces and refuses any other build, leaving the game as it is.
//
// 1. Startup screens. The boot runs in phases (global RVA 0x98F828C). The front-end
//    graph (hash 0xBAAB6434: legal notices, landing, profile, "press Enter", setup) is
//    put on the UI manager by one call at RVA 0x21B8E70; we drop that call, so none of
//    those pages is ever created. Phases 3 and 13 then wait for the state machines those
//    pages drive (RVA 0x21B7099 and 0x21B75BF); we take each wait's exit at once
//    (jne -> jmp). Phase 3 signs the default user in by itself, and the game mode
//    manager then starts the story as it always does.
// 2. Prologue. In a new game the story script (story000) starts the opening cinematic
//    and the prologue with the game's "start script by name hash" (the function in the
//    pointer at RVA 0x6C32278, set while the game starts up). We put our own function in
//    that pointer: it refuses the prologue's scripts (thread id 0, as when a start fails)
//    and passes every other start on. They never run.
// 3. Fade. The story fades the screen out as it starts, and the prologue (refused
//    above) is what would fade it back in. Script fade-outs go through RVA 0x3CE15F0,
//    which we make return at once. A benchmark needs no fade.
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstring>

namespace {

struct TitleInfo {
    std::uint32_t struct_size;
    std::uint32_t version;
    void* image_base;
    std::uint64_t image_size;
    const wchar_t* exe_path;
};

std::uint8_t* g_base = nullptr;

constexpr std::uint32_t kPhase3Wait = 0x21B7097;  // test al, al; jne
constexpr std::uint8_t kPhase3WaitBytes[] = {0x84, 0xC0, 0x75, 0x18};
constexpr std::uint32_t kPhase13Wait = 0x21B75BD;
constexpr std::uint8_t kPhase13WaitBytes[] = {0x84, 0xC0, 0x75, 0x22};
constexpr std::uint32_t kSubmitGraph = 0x21B8E70;  // call: submit the front-end graph
constexpr std::uint8_t kSubmitGraphBytes[] = {0xE8, 0x2B, 0x0A, 0x15, 0x00};

constexpr std::uint32_t kStartScriptSlot = 0x6C32278;
constexpr std::uint32_t kStartScriptStub = 0x4810;  // `xor eax, eax; ret` until it is set
constexpr std::uint8_t kStartScriptStubBytes[] = {0x31, 0xC0, 0xC3};
constexpr std::uint32_t kPrologueScripts[] = {
    0xF024C932,  // introcredits: the opening cinematic
    0xB5DDD565,  // introprologue: the prologue mission
    0x889F3695,  // compoundpttyhouselockup: the prison
    0xCBC14F15,  // compoundpttyabandonedcommunitycenter
    0x71BD9CF7,  // started with introprologue
};

constexpr std::uint32_t kScriptFadeOut = 0x3CE15F0;
constexpr std::uint8_t kScriptFadeOutBytes[] = {0x56, 0x57, 0x53, 0x48, 0x83, 0xEC, 0x70};

bool matches(std::uint32_t rva, const std::uint8_t* bytes, std::size_t size, const char* name) {
    if (std::memcmp(g_base + rva, bytes, size) == 0) return true;
    std::fprintf(stderr, "virage_boot: %s: unexpected code, nothing patched (another build?)\n", name);
    return false;
}

bool write(std::uint32_t rva, const void* bytes, std::size_t size) {
    void* at = g_base + rva;
    DWORD old = 0;
    if (!VirtualProtect(at, size, PAGE_EXECUTE_READWRITE, &old)) return false;
    std::memcpy(at, bytes, size);
    VirtualProtect(at, size, old, &old);
    FlushInstructionCache(GetCurrentProcess(), at, size);
    return true;
}

using StartScript = std::uint64_t (*)(std::uint64_t, void*);
StartScript g_start_original = nullptr;

std::uint64_t start_script(std::uint64_t name, void* arguments) {
    for (const std::uint32_t refused : kPrologueScripts) {
        if (static_cast<std::uint32_t>(name) == refused) return 0;
    }
    return g_start_original(name, arguments);
}

// The pointer is filled while the game starts up: wait for it, then take its place.
DWORD WINAPI wrap_start_script(void*) {
    auto* slot = reinterpret_cast<StartScript volatile*>(g_base + kStartScriptSlot);
    const auto stub = reinterpret_cast<StartScript>(g_base + kStartScriptStub);
    for (int i = 0; i < 600000; ++i) {
        const StartScript current = *slot;
        if (current != nullptr && current != stub) {
            g_start_original = current;
            *slot = &start_script;
            std::fprintf(stderr, "virage_boot: prologue scripts refused\n");
            return 0;
        }
        Sleep(1);
    }
    std::fprintf(stderr, "virage_boot: start-script pointer never set; prologue not refused\n");
    return 1;
}

bool install() {
    // Check every site first, so another build is left entirely as it is.
    if (!matches(kPhase3Wait, kPhase3WaitBytes, sizeof kPhase3WaitBytes, "phase 3 wait") ||
        !matches(kPhase13Wait, kPhase13WaitBytes, sizeof kPhase13WaitBytes, "phase 13 wait") ||
        !matches(kSubmitGraph, kSubmitGraphBytes, sizeof kSubmitGraphBytes, "front-end graph") ||
        !matches(kStartScriptStub, kStartScriptStubBytes, sizeof kStartScriptStubBytes, "start-script stub") ||
        !matches(kScriptFadeOut, kScriptFadeOutBytes, sizeof kScriptFadeOutBytes, "script fade out")) {
        return false;
    }
    const std::uint8_t jump = 0xEB;
    const std::uint8_t nop5[] = {0x0F, 0x1F, 0x44, 0x00, 0x00};
    const std::uint8_t ret = 0xC3;
    if (!write(kPhase3Wait + 2, &jump, 1) || !write(kPhase13Wait + 2, &jump, 1) ||
        !write(kSubmitGraph, nop5, sizeof nop5) || !write(kScriptFadeOut, &ret, 1)) {
        return false;
    }
    HANDLE thread = CreateThread(nullptr, 0, wrap_start_script, nullptr, 0, nullptr);
    if (thread == nullptr) return false;
    CloseHandle(thread);
    std::fprintf(stderr, "virage_boot: startup screens and script fade-outs disabled\n");
    return true;
}

}  // namespace

namespace {

int on_title_mapped(const TitleInfo* title) {
    if (title == nullptr || title->struct_size < sizeof(TitleInfo) || title->image_base == nullptr) return 1;
    if (title->image_size < kStartScriptSlot + 8) return 1;
    g_base = static_cast<std::uint8_t*>(title->image_base);
    return install() ? 0 : 2;
}

}  // namespace

extern "C" __declspec(dllexport) int victory_on_title_mapped(const TitleInfo* title) {
    return on_title_mapped(title);
}

extern "C" __declspec(dllexport) int kelvaroq_on_title_mapped(const TitleInfo* title) {
    return on_title_mapped(title);
}
