import { contextBridge, ipcRenderer } from "electron";

contextBridge.exposeInMainWorld("levitube", {
  getConfig: (): Promise<{ platform: string; backendUrl: string; appVersion: string }> =>
    ipcRenderer.invoke("levitube:get-config"),
  openExternal: (url: string): Promise<void> =>
    ipcRenderer.invoke("levitube:open-external", url),
});
