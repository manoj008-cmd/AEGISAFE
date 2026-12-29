import axios from "axios";
import { demoApi } from "./demoFixtures";

export const DEMO_MODE =
  String(import.meta.env.VITE_DEMO_MODE || "").toLowerCase() === "true";

export const API_BASE =
  import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000";

const client = DEMO_MODE
  ? null
  : axios.create({
      baseURL: API_BASE,
      timeout: 15000,
    });

export async function getSystemInfo() {
  if (DEMO_MODE) return demoApi.getSystemInfo();
  const { data } = await client.get("/api/system");
  return data;
}

export async function getMonitoringStatus() {
  if (DEMO_MODE) return demoApi.getMonitoringStatus();
  const { data } = await client.get("/api/monitoring/status");
  return data;
}

export async function getDetections() {
  if (DEMO_MODE) return demoApi.getDetections();
  const { data } = await client.get("/api/detections");
  return data;
}

export async function toggleDetections(enabled) {
  if (DEMO_MODE) return demoApi.toggleDetections(enabled);
  const { data } = await client.post("/api/detections/toggle", { enabled });
  return data;
}

export async function getViolenceStatus() {
  if (DEMO_MODE) return demoApi.getViolenceStatus();
  const { data } = await client.get("/api/violence/status");
  return data;
}

export async function toggleViolence(enabled) {
  if (DEMO_MODE) return demoApi.toggleViolence(enabled);
  const { data } = await client.post("/api/violence/toggle", { enabled });
  return data;
}

export async function getDistressStatus() {
  if (DEMO_MODE) return demoApi.getDistressStatus();
  const { data } = await client.get("/api/distress/status");
  return data;
}

export async function toggleDistress(enabled) {
  if (DEMO_MODE) return demoApi.toggleDistress(enabled);
  const { data } = await client.post("/api/distress/toggle", { enabled });
  return data;
}

export async function getIncidents(params = {}) {
  if (DEMO_MODE) return demoApi.getIncidents(params);
  const { data } = await client.get("/api/incidents", { params });
  return data;
}

export async function acknowledgeIncident(incidentId) {
  if (DEMO_MODE) return demoApi.acknowledgeIncident(incidentId);
  const { data } = await client.post(`/api/incidents/${incidentId}/acknowledge`);
  return data;
}

export async function resolveIncident(incidentId, note = "") {
  if (DEMO_MODE) return demoApi.resolveIncident(incidentId, note);
  const { data } = await client.post(`/api/incidents/${incidentId}/resolve`, {
    note: note || null,
  });
  return data;
}

export async function deleteIncident(incidentId) {
  if (DEMO_MODE) return demoApi.deleteIncident(incidentId);
  const { data } = await client.delete(`/api/incidents/${incidentId}`);
  return data;
}

export async function getAlertsStatus() {
  if (DEMO_MODE) return demoApi.getAlertsStatus();
  const { data } = await client.get("/api/alerts/status");
  return data;
}

export async function getAlertSettings() {
  if (DEMO_MODE) return demoApi.getAlertSettings();
  const { data } = await client.get("/api/alerts/settings");
  return data;
}

export async function updateAlertSettings(payload) {
  if (DEMO_MODE) return demoApi.updateAlertSettings(payload);
  const { data } = await client.put("/api/alerts/settings", payload);
  return data;
}

export function getEvidenceUrl(relativePath, download = false) {
  if (!relativePath) return null;
  if (DEMO_MODE) return demoApi.getEvidenceUrl(relativePath);
  return `${API_BASE}${relativePath}${download ? "?download=1" : ""}`;
}

export async function getAnalyticsSummary(days = 7) {
  if (DEMO_MODE) return demoApi.getAnalyticsSummary(days);
  const { data } = await client.get("/api/analytics/summary", {
    params: { days },
  });
  return data;
}

export async function getSystemHealth() {
  if (DEMO_MODE) return demoApi.getSystemHealth();
  const { data } = await client.get("/api/system/health");
  return data;
}

export async function getNotificationSettings() {
  if (DEMO_MODE) return demoApi.getNotificationSettings();
  const { data } = await client.get("/api/notifications/settings");
  return data;
}

export async function updateNotificationSettings(payload) {
  if (DEMO_MODE) return demoApi.updateNotificationSettings(payload);
  const { data } = await client.put("/api/notifications/settings", payload);
  return data;
}

export async function testNotification(channel) {
  if (DEMO_MODE) return demoApi.testNotification(channel);
  const { data } = await client.post("/api/notifications/test", { channel });
  return data;
}

export async function getNotificationLogs() {
  if (DEMO_MODE) return demoApi.getNotificationLogs();
  const { data } = await client.get("/api/notifications/logs");
  return data.logs || [];
}

export async function startMonitoring(payload) {
  if (DEMO_MODE) return demoApi.startMonitoring(payload);
  const { data } = await client.post("/api/monitoring/start", payload);
  return data;
}

export async function stopMonitoring() {
  if (DEMO_MODE) return demoApi.stopMonitoring();
  const { data } = await client.post("/api/monitoring/stop");
  return data;
}

export async function listCameras() {
  if (DEMO_MODE) return demoApi.listCameras();
  const { data } = await client.get("/api/video/cameras");
  return data.cameras || [];
}

export async function listUploads() {
  if (DEMO_MODE) return demoApi.listUploads();
  const { data } = await client.get("/api/video/uploads");
  return data.videos || [];
}

export async function uploadVideo(file, onProgress) {
  if (DEMO_MODE) return demoApi.uploadVideo(file, onProgress);
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await client.post("/api/video/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
    timeout: 120000,
    onUploadProgress: (event) => {
      if (onProgress && event.total) {
        onProgress(Math.round((event.loaded * 100) / event.total));
      }
    },
  });
  return data;
}

export async function deleteUpload(filename) {
  if (DEMO_MODE) return demoApi.deleteUpload(filename);
  const { data } = await client.delete(
    `/api/video/uploads/${encodeURIComponent(filename)}`
  );
  return data;
}

export function getStreamUrl(nonce = 0) {
  if (DEMO_MODE) return demoApi.getStreamUrl(nonce);
  return `${API_BASE}/api/video/stream?t=${nonce}`;
}

export function getSnapshotUrl(nonce = 0) {
  if (DEMO_MODE) return demoApi.getSnapshotUrl(nonce);
  return `${API_BASE}/api/video/snapshot?t=${nonce}`;
}
