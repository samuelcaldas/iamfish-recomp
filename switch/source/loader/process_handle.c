/*
 * The homebrew launcher passes a process handle to the .nro. Started directly, as emulators do, there is
 * none, and the code mapping calls refuse the CUR_PROCESS_HANDLE alias. Sending the alias as a copied
 * handle through a session of our own makes the kernel turn it into a real handle (nx-hbloader does this).
 */
#include <string.h>

#include "iamfish_exports.h"
#include "process_handle.h"

#define STACK_BYTES 0x4000
#define THREAD_PRIORITY 0x2C
#define MESSAGE_HANDLE_WORD 3

typedef struct {
    Handle server;
    Handle process;
} Receiver;

/* An IPC message with a special header that carries one copied handle. */
static const u32 COPY_HANDLE_MESSAGE[4] = {0x00000000, 0x80000000, 0x00000002, CUR_PROCESS_HANDLE};

static void receive_handle(void *argument) {
    Receiver *receiver = argument;
    s32 index = 0;
    memset(armGetTls(), 0, sizeof COPY_HANDLE_MESSAGE);
    if (R_SUCCEEDED(svcReplyAndReceive(&index, &receiver->server, 1, INVALID_HANDLE, UINT64_MAX))) {
        receiver->process = ((u32 *)armGetTls())[MESSAGE_HANDLE_WORD];
    }
    svcCloseHandle(receiver->server);
}

/* The request always fails, because the receiver closes the session instead of answering. */
static void send_handle(Handle client) {
    memcpy(armGetTls(), COPY_HANDLE_MESSAGE, sizeof COPY_HANDLE_MESSAGE);
    (void)svcSendSyncRequest(client);
}

static Handle copy_own_handle(void) {
    Receiver receiver = {INVALID_HANDLE, INVALID_HANDLE};
    Handle client = INVALID_HANDLE;
    Thread thread;
    if (R_FAILED(svcCreateSession(&receiver.server, &client, 0, 0))) {
        return INVALID_HANDLE;
    }
    if (R_FAILED(threadCreate(&thread, receive_handle, &receiver, NULL, STACK_BYTES, THREAD_PRIORITY, -2))) {
        svcCloseHandle(receiver.server);
        svcCloseHandle(client);
        return INVALID_HANDLE;
    }
    if (R_SUCCEEDED(threadStart(&thread))) {
        send_handle(client);
        threadWaitForExit(&thread);
    }
    threadClose(&thread);
    svcCloseHandle(client);
    return receiver.process;
}

Handle process_handle_own(void) {
    static Handle handle = INVALID_HANDLE;
    if (handle == INVALID_HANDLE) {
        handle = envGetOwnProcessHandle();
    }
    if (handle == INVALID_HANDLE) {
        handle = copy_own_handle();
        iamfish_log("started without a homebrew launcher; own process handle 0x%x", handle);
    }
    return handle;
}
