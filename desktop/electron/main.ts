import { app, BrowserWindow, ipcMain, shell } from "electron";
import path from "node:path";

const DEV_SERVER_URL = process.env.LEVITUBE_DEV_URL;
const BACKEND_URL = process.env.LEVITUBE_BACKEND_URL || "http://127.0.0.1:8765";

function createMainWindow(): BrowserWindow {
  const win = new BrowserWindow({
    width: 1280,
    height: 840,
    minWidth: 1000,
    minHeight: 680,
    backgroundColor: "#0b0e14",
    title: "LeviTube",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  if (DEV_SERVER_URL) {
    void win.loadURL(DEV_SERVER_URL);
  } else {
    void win.loadFile(path.join(__dirname, "../dist/index.html"));
  }

  win.webContents.setWindowOpenHandler(({ url }) => {
    if (url.startsWith("https://") || url.startsWith("http://")) {
      void shell.openExternal(url);
    }
    return { action: "deny" };
  });

  return win;
}

ipcMain.handle("levitube:get-config", () => ({
  platform: process.platform,
  backendUrl: BACKEND_URL,
  appVersion: app.getVersion(),
}));

ipcMain.handle("levitube:open-external", (_event, url: string) => {
  if (typeof url === "string" && (url.startsWith("https://") || url.startsWith("http://"))) {
    return shell.openExternal(url);
  }
  return undefined;
});

app.whenReady().then(() => {
  createMainWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createMainWindow();
    }
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") {
    app.quit();
  }
});
