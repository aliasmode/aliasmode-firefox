import { watchWindowFit } from "./window-fit.ts";
const { webSocketDebuggerUrl } = await (await fetch("http://127.0.0.1:9555/json/version")).json();
watchWindowFit(webSocketDebuggerUrl, { left: 0, top: 0, width: 1920, height: 1032 }, { screen: { width: 1920, height: 1080 }, log: (m) => console.log(m) });
console.log("watching");
