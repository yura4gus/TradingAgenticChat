/**
 * remoteLog — sends frontend log messages to the backend terminal via Socket.IO.
 *
 * Usage:
 *   import { remoteLog, initRemoteLog } from "@/lib/remote-log";
 *   initRemoteLog(socketInstance);       // call once after socket is ready
 *   remoteLog("some event", { key: 1 }); // logs in terminal as [FRONTEND] some event | {"key":1}
 *   remoteLog.warn("warning");
 *   remoteLog.error("error", { stack });
 */

let _socket: any = null;
let _queue: Array<{ level: string; message: string; payload?: any }> = [];

export function initRemoteLog(socket: any): void {
  _socket = socket;
  // flush queued messages
  for (const entry of _queue) {
    _socket.emit("client_log", entry);
  }
  _queue = [];
}

function _send(level: string, message: string, payload?: any): void {
  const entry = { level, message, payload };

  // Always log to browser console too
  const consoleFn = level === "error" ? console.error : level === "warn" ? console.warn : console.log;
  if (payload !== undefined) {
    consoleFn(`[remoteLog] ${message}`, payload);
  } else {
    consoleFn(`[remoteLog] ${message}`);
  }

  if (_socket?.connected) {
    _socket.emit("client_log", entry);
  } else {
    _queue.push(entry);
  }
}

export function remoteLog(message: string, payload?: any): void {
  _send("info", message, payload);
}

remoteLog.info = (message: string, payload?: any) => _send("info", message, payload);
remoteLog.warn = (message: string, payload?: any) => _send("warn", message, payload);
remoteLog.error = (message: string, payload?: any) => _send("error", message, payload);
remoteLog.debug = (message: string, payload?: any) => _send("debug", message, payload);
