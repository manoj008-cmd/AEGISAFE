import { useCallback, useEffect, useRef, useState } from "react";
import {
  Shield,
  LayoutDashboard,
  Camera,
  Upload,
  AlertTriangle,
  Activity,
  Settings,
  Cpu,
  Wifi,
  CircleDot,
  Video,
  Users,
  ShieldCheck,
  Play,
  Square,
  RefreshCw,
  Trash2,
  Film,
  CheckCircle2,
  AlertCircle,
  Eye,
  EyeOff,
  ShieldAlert,
  PersonStanding,
  Check,
  Download,
  Bell,
  Mail,
  MessageSquare,
  X,
  HardDrive,
  Search,
  PanelLeftClose,
  PanelLeftOpen,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  acknowledgeIncident,
  API_BASE,
  DEMO_MODE,
  deleteIncident,
  deleteUpload,
  getAlertsStatus,
  getAlertSettings,
  getAnalyticsSummary,
  getDetections,
  getDistressStatus,
  getEvidenceUrl,
  getIncidents,
  getMonitoringStatus,
  getNotificationLogs,
  getNotificationSettings,
  getStreamUrl,
  getSystemHealth,
  getSystemInfo,
  getViolenceStatus,
  listCameras,
  listUploads,
  resolveIncident,
  startMonitoring,
  stopMonitoring,
  testNotification,
  toggleDetections,
  toggleDistress,
  toggleViolence,
  updateAlertSettings,
  updateNotificationSettings,
  uploadVideo,
} from "./api";
import "./App.css";

function formatBytes(bytes) {
  if (!bytes) return "0 MB";
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function App() {
  const [system, setSystem] = useState(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [activePage, setActivePage] = useState("Dashboard");

  const [monitoring, setMonitoring] = useState({
    monitoring: false,
    status: "idle",
    source: null,
    source_type: null,
    resolution: null,
    fps: 0,
    frames_captured: 0,
    buffer_size: 0,
    buffer_capacity: 30,
    uptime_seconds: 0,
    message: "No camera connected",
    error: null,
  });

  const [detectionState, setDetectionState] = useState({
    enabled: true,
    tracking_active: false,
    detection_model: "YOLO11n",
    tracker: "ByteTrack",
    device: "cuda:0",
    people_count: 0,
    detections: [],
    inference_ms: 0,
    detection_fps: 0,
    frames_processed: 0,
  });

  const [violenceState, setViolenceState] = useState({
    enabled: true,
    active: false,
    status: "IDLE",
    alert_active: false,
    model_name: "Aleris Violence Detector (X3D-M + ResNet18)",
    architecture: "X3D-M + ResNet18 Fusion (ONNX)",
    license: "Apache-2.0",
    runtime: "ONNX Runtime (CPU)",
    violent_probability: 0,
    violent_pct: 0,
    smoothed_probability: 0,
    smoothed_pct: 0,
    predicted_label: "Non-Violent",
    consecutive_hits: 0,
    required_hits: 3,
    threshold: 0.7,
    inference_ms: 0,
    clips_evaluated: 0,
    scene_gate: "idle",
    recent_predictions: [],
  });

  const [distressState, setDistressState] = useState({
    enabled: true,
    active: false,
    status: "IDLE",
    alert_active: false,
    action_summary: "Waiting for video input",
    model_name: "Human Fall Detection (YOLOv11)",
    device: "cuda:0",
    supported_classes: ["Fallen", "Sitting", "Standing"],
    fallen_count: 0,
    sitting_count: 0,
    standing_count: 0,
    max_fallen_pct: 0,
    consecutive_hits: 0,
    required_hits: 3,
    fallen_duration_sec: 0,
    postures: [],
    inference_ms: 0,
    checks_evaluated: 0,
    scene_gate: "idle",
    recent_events: [],
  });

  const [incidentsState, setIncidentsState] = useState({
    total: 0,
    active_count: 0,
    new_count: 0,
    acknowledged_count: 0,
    resolved_count: 0,
    incidents: [],
  });
  const [alertsStatus, setAlertsStatus] = useState({
    active: false,
    alerts_enabled: true,
    violence_enabled: true,
    fall_enabled: true,
    cooldown_seconds: 20,
    cooldown_remaining: { violence: 0, fall: 0 },
  });
  const [alertSettings, setAlertSettings] = useState({
    alerts_enabled: true,
    violence_enabled: true,
    fall_enabled: true,
    cooldown_seconds: 20,
    violence_confidence_threshold: 0.7,
    fall_confidence_threshold: 0.5,
    min_consecutive_hits: 3,
    require_person_presence: true,
  });
  const [incidentFilterStatus, setIncidentFilterStatus] = useState("ALL");
  const [incidentFilterType, setIncidentFilterType] = useState("all");
  const [resolveNotes, setResolveNotes] = useState({});
  const [wsConnected, setWsConnected] = useState(false);

  const [systemHealth, setSystemHealth] = useState(null);
  const [analytics, setAnalytics] = useState({
    total_incidents: 0,
    active_incidents: 0,
    by_type: { violence: 0, fall: 0 },
    by_severity: { CRITICAL: 0, HIGH: 0, MEDIUM: 0 },
    by_status: { NEW: 0, ACKNOWLEDGED: 0, RESOLVED: 0 },
    daily_trend: [],
    notifications: { sent: 0, failed: 0 },
  });
  const [telemetryHistory, setTelemetryHistory] = useState([]);
  const [notificationSettings, setNotificationSettings] = useState({
    email_enabled: false,
    smtp_host: "smtp.gmail.com",
    smtp_port: 587,
    smtp_username: "",
    smtp_password: "",
    email_from: "",
    email_recipients: "",
    use_tls: true,
    sms_enabled: false,
    textbee_api_key: "",
    textbee_device_id: "",
    sms_recipients: "",
  });
  const [notificationLogs, setNotificationLogs] = useState([]);
  const [selectedEvidence, setSelectedEvidence] = useState(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdQuery, setCmdQuery] = useState("");
  const [cmdIndex, setCmdIndex] = useState(0);
  const cmdInputRef = useRef(null);

  const [cameras, setCameras] = useState([]);
  const [selectedCamera, setSelectedCamera] = useState("0");
  const [ipUrl, setIpUrl] = useState("http://192.168.1.5:8080/video");
  const [uploads, setUploads] = useState([]);
  const [selectedVideo, setSelectedVideo] = useState("");
  const [loopVideo, setLoopVideo] = useState(true);

  const [sourceTab, setSourceTab] = useState("webcam");
  const [busyAction, setBusyAction] = useState(false);
  const [scanningCameras, setScanningCameras] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [streamNonce, setStreamNonce] = useState(() => Date.now());
  const [streamError, setStreamError] = useState(false);

  const fileInputRef = useRef(null);

  const refreshIncidents = useCallback(async () => {
    try {
      const data = await getIncidents({
        status: incidentFilterStatus,
        incident_type: incidentFilterType,
      });
      setIncidentsState(data);
    } catch {
      // Ignore while backend is offline.
    }
  }, [incidentFilterStatus, incidentFilterType]);

  const refreshSystemAndStatus = useCallback(async () => {
    try {
      const [
        sysData,
        statusData,
        detData,
        vioData,
        disData,
        alStatus,
        incData,
        healthData,
        analyticsData,
      ] = await Promise.all([
        getSystemInfo(),
        getMonitoringStatus(),
        getDetections(),
        getViolenceStatus(),
        getDistressStatus(),
        getAlertsStatus(),
        getIncidents({
          status: incidentFilterStatus,
          incident_type: incidentFilterType,
        }),
        getSystemHealth(),
        getAnalyticsSummary(7),
      ]);
      setSystem(sysData);
      setMonitoring(statusData);
      setDetectionState(detData);
      setViolenceState(vioData);
      setDistressState(disData);
      setAlertsStatus(alStatus);
      setIncidentsState(incData);
      setSystemHealth(healthData);
      setAnalytics(analyticsData);
      setTelemetryHistory((prev) => [
        ...prev.slice(-19),
        {
          time: new Date().toLocaleTimeString([], {
            hour12: false,
            minute: "2-digit",
            second: "2-digit",
          }),
          violencePct: Number((vioData.violent_pct || 0).toFixed(1)),
          people: detData.people_count || 0,
        },
      ]);
      setBackendOnline(true);
    } catch {
      setBackendOnline(false);
    }
  }, [incidentFilterStatus, incidentFilterType]);

  const refreshCameras = useCallback(async () => {
    setScanningCameras(true);
    try {
      const detected = await listCameras();
      setCameras(detected);
      if (detected.length > 0) {
        setSelectedCamera(String(detected[0].index));
      }
    } catch {
      // Backend offline or busy; keep existing camera list.
    } finally {
      setScanningCameras(false);
    }
  }, []);

  const refreshUploads = useCallback(async () => {
    try {
      const list = await listUploads();
      setUploads(list);
      setSelectedVideo((prev) => {
        if (prev && list.some((item) => item.filename === prev)) return prev;
        return list.length > 0 ? list[0].filename : "";
      });
    } catch {
      // Ignore transient errors while backend is starting.
    }
  }, []);

  const refreshSettings = useCallback(async () => {
    try {
      const [cfg, notifCfg, logs] = await Promise.all([
        getAlertSettings(),
        getNotificationSettings(),
        getNotificationLogs(),
      ]);
      setAlertSettings(cfg);
      setNotificationSettings(notifCfg);
      setNotificationLogs(logs);
    } catch {
      // Ignore while offline.
    }
  }, []);

  useEffect(() => {
    refreshSystemAndStatus();
    refreshCameras();
    refreshUploads();
    refreshSettings();
  }, [refreshSystemAndStatus, refreshCameras, refreshUploads, refreshSettings]);

  useEffect(() => {
    if (DEMO_MODE) {
      setWsConnected(false);
      return undefined;
    }

    const wsUrl = API_BASE.replace(/^http/, "ws") + "/ws/alerts";
    let ws;
    let reconnectTimer;
    let stopped = false;

    const connect = () => {
      ws = new WebSocket(wsUrl);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        if (!stopped) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === "incident_alert" && msg.incident) {
            setFeedback({
              type: "error",
              text: `${msg.incident.title} (${msg.incident.incident_code}) — ${msg.incident.confidence_pct.toFixed(1)}%`,
            });
            refreshIncidents();
            setTimeout(() => {
              getNotificationLogs().then(setNotificationLogs).catch(() => {});
            }, 1500);
          } else if (
            msg.type === "incident_updated" ||
            msg.type === "incident_deleted"
          ) {
            refreshIncidents();
          }
        } catch {
          // Ignore malformed message.
        }
      };
    };

    connect();
    return () => {
      stopped = true;
      clearTimeout(reconnectTimer);
      if (ws) ws.close();
    };
  }, [refreshIncidents]);

  useEffect(() => {
    const intervalMs = monitoring.monitoring ? 1000 : 4000;
    const interval = setInterval(refreshSystemAndStatus, intervalMs);
    return () => clearInterval(interval);
  }, [monitoring.monitoring, refreshSystemAndStatus]);

  const handleToggleDetection = async () => {
    try {
      const updated = await toggleDetections(!detectionState.enabled);
      setDetectionState(updated);
      setStreamNonce(Date.now());
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Failed to toggle detection";
      setFeedback({ type: "error", text: detail });
    }
  };

  const handleToggleViolence = async () => {
    try {
      const updated = await toggleViolence(!violenceState.enabled);
      setViolenceState(updated);
    } catch (err) {
      const detail =
        err.response?.data?.detail ||
        err.message ||
        "Failed to toggle violence detection";
      setFeedback({ type: "error", text: detail });
    }
  };

  const handleToggleDistress = async () => {
    try {
      const updated = await toggleDistress(!distressState.enabled);
      setDistressState(updated);
    } catch (err) {
      const detail =
        err.response?.data?.detail ||
        err.message ||
        "Failed to toggle distress analysis";
      setFeedback({ type: "error", text: detail });
    }
  };

  const handleAcknowledgeIncident = async (id) => {
    try {
      await acknowledgeIncident(id);
      await refreshIncidents();
      setFeedback({ type: "success", text: `Incident #${id} acknowledged.` });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Acknowledge failed";
      setFeedback({ type: "error", text: detail });
    }
  };

  const handleResolveIncident = async (id) => {
    try {
      await resolveIncident(id, resolveNotes[id] || "");
      await refreshIncidents();
      setFeedback({ type: "success", text: `Incident #${id} resolved.` });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Resolve failed";
      setFeedback({ type: "error", text: detail });
    }
  };

  const handleDeleteIncident = async (id) => {
    try {
      await deleteIncident(id);
      await refreshIncidents();
      setFeedback({ type: "success", text: `Incident #${id} deleted.` });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Delete failed";
      setFeedback({ type: "error", text: detail });
    }
  };

  const handleSaveAlertSettings = async (event) => {
    event.preventDefault();
    setBusyAction(true);
    try {
      const saved = await updateAlertSettings(alertSettings);
      setAlertSettings(saved);
      await refreshSystemAndStatus();
      setFeedback({ type: "success", text: "Alert validation settings saved." });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Could not save settings";
      setFeedback({ type: "error", text: detail });
    } finally {
      setBusyAction(false);
    }
  };

  const handleSaveNotificationSettings = async (event) => {
    event.preventDefault();
    setBusyAction(true);
    try {
      const saved = await updateNotificationSettings(notificationSettings);
      setNotificationSettings(saved);
      setFeedback({
        type: "success",
        text: "Notification settings (SMTP & TextBee) saved.",
      });
    } catch (err) {
      const detail =
        err.response?.data?.detail ||
        err.message ||
        "Could not save notification settings";
      setFeedback({ type: "error", text: detail });
    } finally {
      setBusyAction(false);
    }
  };

  const handleTestNotification = async (channel) => {
    setBusyAction(true);
    try {
      await updateNotificationSettings(notificationSettings);
      const res = await testNotification(channel);
      const logs = await getNotificationLogs();
      setNotificationLogs(logs);
      setFeedback({
        type: res.sent ? "success" : "error",
        text: res.detail,
      });
    } catch (err) {
      const detail =
        err.response?.data?.detail ||
        err.message ||
        `Test ${channel} notification failed`;
      setFeedback({ type: "error", text: detail });
    } finally {
      setBusyAction(false);
    }
  };

  const handleStartSource = async (sourceType, sourceValue) => {
    setBusyAction(true);
    setFeedback(null);
    setStreamError(false);
    try {
      const status = await startMonitoring({
        source_type: sourceType,
        source: sourceType === "webcam" ? Number(sourceValue) : sourceValue,
        loop: sourceType === "video_file" ? loopVideo : false,
      });
      setMonitoring(status);
      setStreamNonce(Date.now());
      setFeedback({
        type: "success",
        text: `Started monitoring: ${status.source}`,
      });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Failed to start source";
      setFeedback({ type: "error", text: detail });
    } finally {
      setBusyAction(false);
    }
  };

  const handleStopMonitoring = async () => {
    setBusyAction(true);
    setFeedback(null);
    try {
      const status = await stopMonitoring();
      setMonitoring(status);
      setStreamError(false);
      setFeedback({ type: "success", text: "Monitoring stopped." });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Failed to stop monitoring";
      setFeedback({ type: "error", text: detail });
    } finally {
      setBusyAction(false);
    }
  };

  const handleFileUpload = async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    setFeedback(null);
    setUploadProgress(0);
    try {
      const res = await uploadVideo(file, setUploadProgress);
      await refreshUploads();
      setSelectedVideo(res.filename);
      setSourceTab("video_file");
      setFeedback({
        type: "success",
        text: `Uploaded ${res.filename} (${res.resolution}${
          res.fps ? `, ${res.fps} FPS` : ""
        })`,
      });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Video upload failed";
      setFeedback({ type: "error", text: detail });
    } finally {
      setUploadProgress(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleDeleteUpload = async (filename) => {
    setFeedback(null);
    try {
      await deleteUpload(filename);
      await refreshUploads();
      setFeedback({ type: "success", text: `Deleted ${filename}` });
    } catch (err) {
      const detail =
        err.response?.data?.detail || err.message || "Could not delete file";
      setFeedback({ type: "error", text: detail });
    }
  };

  const menu = [
    { name: "Dashboard", icon: LayoutDashboard },
    { name: "Live Monitoring", icon: Camera },
    { name: "Video Analysis", icon: Upload },
    { name: "Incident History", icon: AlertTriangle },
    { name: "Analytics", icon: Activity },
    { name: "Settings", icon: Settings },
  ];

  const commands = [
    ...menu.map((item) => ({
      id: `nav-${item.name}`,
      label: `Go to ${item.name}`,
      hint: "Navigation",
      action: () => setActivePage(item.name),
    })),
    monitoring.monitoring
      ? {
          id: "stop-monitoring",
          label: "Stop Active Monitoring",
          hint: "Video Source",
          action: () => handleStopMonitoring(),
        }
      : DEMO_MODE
        ? {
            id: "start-sample-clip",
            label: "Play Sample Demo Clip",
            hint: "Demo Mode",
            action: () =>
              handleStartSource(
                "video_file",
                selectedVideo || "sample_demo_monitoring.mp4"
              ),
          }
        : {
            id: "start-webcam",
            label: "Start Laptop Webcam (#0)",
            hint: "Video Source",
            action: () => handleStartSource("webcam", selectedCamera),
          },
    {
      id: "toggle-overlay",
      label: detectionState.enabled
        ? "Turn OFF AI Bounding Box Overlay"
        : "Turn ON AI Bounding Box Overlay",
      hint: "YOLO11n + ByteTrack",
      action: () => handleToggleDetection(),
    },
    {
      id: "toggle-violence",
      label: violenceState.enabled
        ? "Pause Violence Detection"
        : "Enable Violence Detection",
      hint: "X3D-M + ResNet18",
      action: () => handleToggleViolence(),
    },
    {
      id: "toggle-distress",
      label: distressState.enabled
        ? "Pause Distress / Fall Analysis"
        : "Enable Distress / Fall Analysis",
      hint: "YOLOv11 Fall",
      action: () => handleToggleDistress(),
    },
  ];

  const filteredCommands = commands.filter((c) =>
    c.label.toLowerCase().includes(cmdQuery.trim().toLowerCase())
  );

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((prev) => !prev);
        setCmdQuery("");
        setCmdIndex(0);
      } else if (e.key === "Escape") {
        setCmdOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (cmdOpen) {
      setTimeout(() => cmdInputRef.current?.focus(), 20);
    }
  }, [cmdOpen]);

  const runCommand = (cmd) => {
    if (!cmd) return;
    setCmdOpen(false);
    setCmdQuery("");
    cmd.action();
  };

  const renderLiveMonitorPanel = (expanded = false) => (
    <div className={expanded ? "panel camera-panel expanded" : "panel camera-panel"}>
      <div className="panel-header">
        <h3>
          <Video size={19} /> Live Monitoring
        </h3>
        <div className="header-actions">
          <button
            className="btn btn-secondary btn-sm"
            onClick={handleToggleDetection}
            disabled={!backendOnline}
            title="Toggle YOLO11n + ByteTrack bounding boxes"
          >
            {detectionState.enabled ? <Eye size={13} /> : <EyeOff size={13} />}
            {detectionState.enabled ? "AI Overlay ON" : "AI Overlay OFF"}
          </button>
          <span className={monitoring.monitoring ? "live-badge" : "waiting"}>
            {monitoring.monitoring && <span className="pulse-dot emerald" />}
            {monitoring.monitoring ? "LIVE" : "STANDBY"}
          </span>
          {monitoring.monitoring && (
            <button
              className="btn btn-danger btn-sm"
              onClick={handleStopMonitoring}
              disabled={busyAction}
            >
              <Square size={13} /> Stop
            </button>
          )}
        </div>
      </div>

      {monitoring.monitoring && !streamError ? (
        <div className="stream-wrapper">
          <img
            key={streamNonce}
            src={getStreamUrl(streamNonce)}
            alt="AegisSafe live stream"
            className="live-feed"
            onError={() => setStreamError(true)}
          />
        </div>
      ) : (
        <div className="camera-placeholder tactical-hud">
          <span className="hud-corner tl" />
          <span className="hud-corner tr" />
          <span className="hud-corner bl" />
          <span className="hud-corner br" />
          <div className="hud-scanline" />
          <div className="hud-icon-ring">
            <Camera size={28} />
          </div>
          <h3>
            {streamError ? "Stream Preview Interrupted" : "Awaiting Video Feed"}
          </h3>
          <p>
            {streamError
              ? "Click Retry Stream or select another source to reconnect."
              : "Select an input source below to initialize YOLO11n + ByteTrack, Violence, and Fall analysis."}
          </p>
          {streamError ? (
            <button
              className="btn btn-primary btn-sm"
              onClick={() => {
                setStreamError(false);
                setStreamNonce(Date.now());
              }}
            >
              <RefreshCw size={14} /> Retry Stream
            </button>
          ) : (
            <div className="hud-quick-actions">
              <button
                className="hud-pill primary"
                disabled={busyAction || !backendOnline || DEMO_MODE}
                onClick={() => handleStartSource("webcam", selectedCamera)}
                title={
                  DEMO_MODE
                    ? "Webcam requires Local Mode (FastAPI + OpenCV)"
                    : "Start laptop webcam"
                }
              >
                <Camera size={13} />{" "}
                {DEMO_MODE ? "Webcam (Local Only)" : "Start Webcam"}
              </button>
              <button
                className="hud-pill"
                disabled={DEMO_MODE}
                onClick={() => {
                  setSourceTab("ip_camera");
                  setActivePage("Live Monitoring");
                }}
                title={
                  DEMO_MODE
                    ? "RTSP/IP camera streaming requires Local Mode"
                    : "Configure IP camera stream"
                }
              >
                <Wifi size={13} />{" "}
                {DEMO_MODE ? "IP Camera (Local Only)" : "IP Camera (RTSP)"}
              </button>
              <button
                className="hud-pill"
                onClick={() =>
                  DEMO_MODE
                    ? handleStartSource(
                        "video_file",
                        selectedVideo || "sample_demo_monitoring.mp4"
                      )
                    : setActivePage("Video Analysis")
                }
              >
                <Upload size={13} />{" "}
                {DEMO_MODE ? "Play Sample Video" : "Upload Test Video"}
              </button>
            </div>
          )}
        </div>
      )}

      <div className="camera-footer mono-hud">
        <span>SRC: {monitoring.source || "IDLE"}</span>
        <span>RES: {monitoring.resolution || "--"}</span>
        <span>FPS: {monitoring.monitoring ? monitoring.fps : "--"}</span>
        <span>
          AI:{" "}
          {detectionState.tracking_active
            ? `${detectionState.detection_fps} FPS (${detectionState.inference_ms} ms)`
            : "YOLO11n + ByteTrack"}
        </span>
        <span>
          BUF: {monitoring.buffer_size}/{monitoring.buffer_capacity}
        </span>
      </div>
    </div>
  );

  const renderTrackingPanel = () => (
    <div className="panel tracking-panel">
      <div className="panel-header">
        <h3>
          <Users size={19} /> Person Tracking (YOLO11n + ByteTrack)
        </h3>
        <span
          className={
            detectionState.tracking_active ? "live-badge" : "waiting"
          }
        >
          {detectionState.tracking_active ? "TRACKING ACTIVE" : "STANDBY"}
        </span>
      </div>

      <div className="tracking-meta">
        <span>
          Detection: <strong>{detectionState.detection_model}</strong>
        </span>
        <span>
          Tracker: <strong>{detectionState.tracker}</strong>
        </span>
        <span>
          People Detected: <strong>{detectionState.people_count}</strong>
        </span>
        <span>
          Device: <strong>{detectionState.device}</strong>
        </span>
      </div>

      {detectionState.detections.length === 0 ? (
        <p className="helper-text">
          {monitoring.monitoring
            ? detectionState.enabled
              ? "Scanning active video feed — no people currently in frame."
              : "AI overlay is paused. Turn on AI Overlay to detect people."
            : "Start any camera or video file to track people with persistent IDs."}
        </p>
      ) : (
        <div className="tracking-table-wrap">
          <table className="tracking-table">
            <thead>
              <tr>
                <th>Person ID</th>
                <th>Confidence</th>
                <th>Bounding Box</th>
              </tr>
            </thead>
            <tbody>
              {detectionState.detections.map((person) => (
                <tr key={person.track_id}>
                  <td>
                    <span className="person-pill">{person.label}</span>
                  </td>
                  <td>
                    <div className="conf-cell">
                      <div className="conf-bar">
                        <div
                          className="conf-fill"
                          style={{
                            width: `${Math.min(100, person.confidence_pct)}%`,
                          }}
                        />
                      </div>
                      <strong>{person.confidence_pct.toFixed(1)}%</strong>
                    </div>
                  </td>
                  <td className="bbox-cell">
                    [{person.bbox.join(", ")}]
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );

  const renderViolencePanel = () => {
    const statusClass =
      violenceState.status === "VIOLENCE_CONFIRMED"
        ? "alert"
        : violenceState.status === "SUSPICIOUS"
          ? "suspicious"
          : violenceState.status === "NORMAL"
            ? "normal"
            : "buffering";

    return (
      <div className="panel violence-panel">
        <div className="panel-header">
          <h3>
            <ShieldAlert size={19} /> Violence Detection (X3D-M + ResNet18)
          </h3>
          <div className="header-actions">
            <button
              className="btn btn-secondary btn-sm"
              onClick={handleToggleViolence}
              disabled={!backendOnline}
            >
              {violenceState.enabled ? "Violence AI ON" : "Violence AI OFF"}
            </button>
            <span className={`status-pill ${statusClass}`}>
              {violenceState.status}
            </span>
          </div>
        </div>

        <div className="tracking-meta">
          <span>
            Model: <strong>Aleris X3D-M + ResNet18</strong>
          </span>
          <span>
            Runtime: <strong>{violenceState.runtime}</strong>
          </span>
          <span>
            Latency: <strong>{violenceState.inference_ms || "--"} ms</strong>
          </span>
          <span>
            Validation:{" "}
            <strong>
              {violenceState.consecutive_hits}/{violenceState.required_hits} clips
            </strong>
          </span>
        </div>

        <div className="meter-block">
          <div className="meter-row">
            <span>Latest Clip Violence Probability</span>
            <strong>{violenceState.violent_pct?.toFixed(1) || "0.0"}%</strong>
          </div>
          <div className="meter-bar">
            <div
              className={`meter-fill ${statusClass}`}
              style={{
                width: `${Math.min(100, violenceState.violent_pct || 0)}%`,
              }}
            />
          </div>

          <div className="meter-row">
            <span>
              Temporally Smoothed Score (threshold{" "}
              {Math.round((violenceState.threshold || 0.7) * 100)}%)
            </span>
            <strong>{violenceState.smoothed_pct?.toFixed(1) || "0.0"}%</strong>
          </div>
          <div className="meter-bar">
            <div
              className={`meter-fill ${statusClass}`}
              style={{
                width: `${Math.min(100, violenceState.smoothed_pct || 0)}%`,
              }}
            />
          </div>
        </div>

        <p className="helper-text">
          {violenceState.scene_gate === "no_people"
            ? "Empty-scene guard active: zero people detected, skipping violence alerts."
            : `Clips evaluated: ${violenceState.clips_evaluated} • Gate: ${violenceState.scene_gate}`}
        </p>

        {violenceState.recent_predictions?.length > 0 && (
          <div className="recent-clips">
            <h4>Recent Clip Evaluations</h4>
            {violenceState.recent_predictions.slice(0, 5).map((item, idx) => (
              <div key={`${item.timestamp}-${idx}`} className="clip-row">
                <span>
                  {new Date(item.timestamp * 1000).toLocaleTimeString()} •{" "}
                  <strong>{item.predicted_label}</strong>
                </span>
                <span>
                  Raw {item.violent_pct.toFixed(1)}% / Avg{" "}
                  {item.smoothed_pct.toFixed(1)}% ({item.inference_ms} ms)
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  };

  const renderDistressPanel = () => {
    const statusClass =
      distressState.status === "FALL_DETECTED" ||
      distressState.status === "PROLONGED_LYING"
        ? "alert"
        : distressState.status === "POSSIBLE_FALL"
          ? "suspicious"
          : distressState.status === "NORMAL"
            ? "normal"
            : "buffering";

    return (
      <div className="panel distress-panel">
        <div className="panel-header">
          <h3>
            <PersonStanding size={19} /> Distress & Posture Analysis
          </h3>
          <div className="header-actions">
            <button
              className="btn btn-secondary btn-sm"
              onClick={handleToggleDistress}
              disabled={!backendOnline}
            >
              {distressState.enabled ? "Distress AI ON" : "Distress AI OFF"}
            </button>
            <span className={`status-pill ${statusClass}`}>
              {distressState.status}
            </span>
          </div>
        </div>

        <div className="tracking-meta">
          <span>
            Model: <strong>YOLOv11 Fall Detection</strong>
          </span>
          <span>
            Device: <strong>{distressState.device}</strong>
          </span>
          <span>
            Latency: <strong>{distressState.inference_ms || "--"} ms</strong>
          </span>
          <span>
            Fall Persistence:{" "}
            <strong>
              {distressState.consecutive_hits}/{distressState.required_hits} (
              {distressState.fallen_duration_sec}s)
            </strong>
          </span>
        </div>

        <div className="posture-grid">
          <div className="posture-chip fallen">
            <span>Fallen</span>
            <strong>{distressState.fallen_count}</strong>
          </div>
          <div className="posture-chip sitting">
            <span>Sitting</span>
            <strong>{distressState.sitting_count}</strong>
          </div>
          <div className="posture-chip standing">
            <span>Standing</span>
            <strong>{distressState.standing_count}</strong>
          </div>
        </div>

        <p className="helper-text">
          {distressState.action_summary} • Supported labels: Fallen, Sitting,
          Standing ({distressState.checks_evaluated} checks)
        </p>

        {distressState.postures?.length > 0 && (
          <div className="recent-clips">
            <h4>Detected Postures</h4>
            {distressState.postures.slice(0, 6).map((item, idx) => (
              <div key={`${item.class_id}-${idx}`} className="clip-row">
                <span>
                  <strong>{item.person_label || `Subject #${idx + 1}`}</strong>{" "}
                  → {item.label}
                </span>
                <span>{item.confidence_pct.toFixed(1)}%</span>
              </div>
            ))}
          </div>
        )}

        {distressState.recent_events?.length > 0 && (
          <div className="recent-clips">
            <h4>Recent Fall / Distress Events</h4>
            {distressState.recent_events.slice(0, 4).map((ev, idx) => (
              <div key={`${ev.timestamp}-${idx}`} className="clip-row">
                <span>
                  {new Date(ev.timestamp * 1000).toLocaleTimeString()} •{" "}
                  <strong>{ev.status}</strong>
                </span>
                <span>
                  Fallen: {ev.fallen_count} ({ev.max_fallen_pct.toFixed(1)}%,{" "}
                  {ev.duration_sec}s)
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  };

  const renderSourceControls = () => (
    <div className="panel">
      <div className="panel-header">
        <h3>Video Input Sources</h3>
        <div className="tab-pills">
          <button
            className={sourceTab === "webcam" ? "pill active" : "pill"}
            onClick={() => setSourceTab("webcam")}
          >
            <Camera size={13} /> Webcam
          </button>
          <button
            className={sourceTab === "ip_camera" ? "pill active" : "pill"}
            onClick={() => setSourceTab("ip_camera")}
          >
            <Wifi size={13} /> IP Stream
          </button>
          <button
            className={sourceTab === "video_file" ? "pill active" : "pill"}
            onClick={() => setSourceTab("video_file")}
          >
            <Upload size={13} /> Video File
          </button>
        </div>
      </div>

      {sourceTab === "webcam" && (
        <div className="source-body">
          <div className="field-row">
            <label htmlFor="webcam-select">Laptop Camera Device</label>
            <div className="inline-group">
              <select
                id="webcam-select"
                className="input-control"
                value={selectedCamera}
                onChange={(e) => setSelectedCamera(e.target.value)}
              >
                {cameras.length > 0 ? (
                  cameras.map((cam) => (
                    <option key={cam.index} value={String(cam.index)}>
                      {cam.name} ({cam.resolution})
                    </option>
                  ))
                ) : (
                  <>
                    <option value="0">Laptop Webcam #0 (Default)</option>
                    <option value="1">Camera #1</option>
                  </>
                )}
              </select>
              <button
                className="btn btn-secondary"
                onClick={refreshCameras}
                disabled={scanningCameras}
                title="Scan connected cameras"
              >
                <RefreshCw
                  size={15}
                  className={scanningCameras ? "spin" : ""}
                />
              </button>
            </div>
          </div>
          <p className="helper-text">
            {DEMO_MODE
              ? "Webcam capture requires Local Mode (FastAPI + OpenCV)."
              : cameras.length > 0
                ? `${cameras.length} local camera device(s) detected.`
                : "No camera auto-detected yet — click Scan or start Camera #0."}
          </p>
          <div className="action-row">
            <button
              className="btn btn-primary"
              disabled={busyAction || !backendOnline || DEMO_MODE}
              onClick={() => handleStartSource("webcam", selectedCamera)}
            >
              <Play size={15} /> Start Webcam
            </button>
            {monitoring.monitoring && (
              <button
                className="btn btn-danger"
                disabled={busyAction}
                onClick={handleStopMonitoring}
              >
                <Square size={15} /> Stop Monitoring
              </button>
            )}
          </div>
        </div>
      )}

      {sourceTab === "ip_camera" && (
        <div className="source-body">
          <div className="field-row">
            <label htmlFor="ip-url-input">Android IP Webcam / RTSP URL</label>
            <input
              id="ip-url-input"
              type="text"
              className="input-control"
              value={ipUrl}
              onChange={(e) => setIpUrl(e.target.value)}
              placeholder="http://192.168.1.5:8080/video"
            />
          </div>
          <p className="helper-text">
            {DEMO_MODE
              ? "RTSP / IP camera streaming is disabled in Recruiter Demo Mode (requires Local Mode)."
              : (
                  <>
                    Supports HTTP MJPEG (e.g. Android IP Webcam <code>/video</code>) and
                    RTSP streams.
                  </>
                )}
          </p>
          <div className="action-row">
            <button
              className="btn btn-primary"
              disabled={busyAction || !backendOnline || !ipUrl.trim() || DEMO_MODE}
              onClick={() => handleStartSource("ip_camera", ipUrl.trim())}
            >
              <Play size={15} /> Connect IP Stream
            </button>
            {monitoring.monitoring && (
              <button
                className="btn btn-danger"
                disabled={busyAction}
                onClick={handleStopMonitoring}
              >
                <Square size={15} /> Stop Monitoring
              </button>
            )}
          </div>
        </div>
      )}

      {sourceTab === "video_file" && (
        <div className="source-body">
          <div className="field-row">
            <label>Upload Video (MP4, AVI, MOV)</label>
            <div className="inline-group">
              <input
                ref={fileInputRef}
                type="file"
                accept=".mp4,.avi,.mov,video/mp4,video/x-msvideo,video/quicktime"
                className="file-input"
                disabled={DEMO_MODE}
                onChange={handleFileUpload}
              />
            </div>
            {DEMO_MODE && (
              <p className="helper-text">
                Disabled in Recruiter Demo Mode — choose a prepared sample clip below.
              </p>
            )}
            {uploadProgress !== null && (
              <div className="progress-bar">
                <div
                  className="progress-fill"
                  style={{ width: `${uploadProgress}%` }}
                />
                <span>Uploading {uploadProgress}%</span>
              </div>
            )}
          </div>

          <div className="field-row">
            <label htmlFor="video-select">Available Videos</label>
            <select
              id="video-select"
              className="input-control"
              value={selectedVideo}
              onChange={(e) => setSelectedVideo(e.target.value)}
            >
              {uploads.length === 0 ? (
                <option value="">No videos uploaded yet</option>
              ) : (
                uploads.map((vid) => (
                  <option key={`${vid.location}-${vid.filename}`} value={vid.filename}>
                    {vid.filename} ({formatBytes(vid.size_bytes)} • {vid.location})
                  </option>
                ))
              )}
            </select>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={loopVideo}
              onChange={(e) => setLoopVideo(e.target.checked)}
            />
            Loop uploaded video continuously during preview
          </label>

          <div className="action-row">
            <button
              className="btn btn-primary"
              disabled={busyAction || !backendOnline || !selectedVideo}
              onClick={() => handleStartSource("video_file", selectedVideo)}
            >
              <Play size={15} /> Stream Video File
            </button>
            {monitoring.monitoring && (
              <button
                className="btn btn-danger"
                disabled={busyAction}
                onClick={handleStopMonitoring}
              >
                <Square size={15} /> Stop Monitoring
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );

  const peopleSpark = telemetryHistory.map((pt) => pt.people);
  const violenceSpark = telemetryHistory.map((pt) => pt.violencePct);
  const vramPct =
    systemHealth?.gpu?.vram_total_mb > 0
      ? (systemHealth.gpu.vram_allocated_mb / systemHealth.gpu.vram_total_mb) *
        100
      : 0;

  return (
    <div className="app">
      <aside className={sidebarCollapsed ? "sidebar collapsed" : "sidebar"}>
        <div className="brand">
          <div className="brand-icon">
            <Shield size={23} />
          </div>
          {!sidebarCollapsed && (
            <div className="brand-text">
              <h2>AegisSafe</h2>
              <span>AI SAFETY INTELLIGENCE</span>
            </div>
          )}
          <button
            className="collapse-btn"
            onClick={() => setSidebarCollapsed((c) => !c)}
            title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {sidebarCollapsed ? (
              <PanelLeftOpen size={15} />
            ) : (
              <PanelLeftClose size={15} />
            )}
          </button>
        </div>
        {!sidebarCollapsed && <p className="nav-label">MAIN MENU</p>}
        <nav>
          {menu.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.name}
                className={
                  activePage === item.name ? "nav-item active" : "nav-item"
                }
                onClick={() => setActivePage(item.name)}
                title={item.name}
              >
                <Icon size={18} />
                {!sidebarCollapsed && <span>{item.name}</span>}
              </button>
            );
          })}
        </nav>
        <div className="sidebar-bottom">
          <ShieldCheck size={17} />
          {!sidebarCollapsed && <span>AegisSafe Engine v2.4</span>}
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <h1>{activePage}</h1>
            <p>Real-time AI-powered safety monitoring</p>
          </div>
          <div className="topbar-actions">
            <button
              className="cmd-trigger"
              onClick={() => {
                setCmdOpen(true);
                setCmdQuery("");
                setCmdIndex(0);
              }}
              title="Open Quick Command Palette (Ctrl+K)"
            >
              <Search size={13} />
              <span>Quick Command...</span>
              <kbd>Ctrl K</kbd>
            </button>
            <div className="connection">
              <span
                className={
                  DEMO_MODE
                    ? "pulse-dot emerald"
                    : backendOnline
                      ? "pulse-dot emerald"
                      : "pulse-dot rose"
                }
              />
              {DEMO_MODE
                ? "Demo Mode (Static)"
                : backendOnline
                  ? "Backend Online"
                  : "Backend Offline"}
            </div>
          </div>
        </header>

        {DEMO_MODE && (
          <div className="demo-banner">
            <ShieldCheck size={16} />
            <span>
              <strong>RECRUITER DEMO — SAMPLE DATA — NO LIVE AI INFERENCE</strong>
              {" · "}Static showcase mode (zero localhost calls). Live webcam,
              RTSP, uploads, and real Email/SMS dispatch run in Local Mode.
            </span>
          </div>
        )}

        {feedback && (
          <div className={`feedback-banner ${feedback.type}`}>
            {feedback.type === "success" ? (
              <CheckCircle2 size={16} />
            ) : (
              <AlertCircle size={16} />
            )}
            <span>{feedback.text}</span>
          </div>
        )}

        {violenceState.alert_active && (
          <div className="alert-banner">
            <ShieldAlert size={18} />
            <span>
              VIOLENCE CONFIRMED — Smoothed score{" "}
              {violenceState.smoothed_pct.toFixed(1)}% (
              {violenceState.consecutive_hits} consecutive clips)
            </span>
          </div>
        )}

        {distressState.alert_active && (
          <div className="alert-banner">
            <PersonStanding size={18} />
            <span>
              DISTRESS ALERT ({distressState.status}) —{" "}
              {distressState.action_summary} (Fallen:{" "}
              {distressState.fallen_count}, Duration:{" "}
              {distressState.fallen_duration_sec}s)
            </span>
          </div>
        )}

        {activePage === "Dashboard" && (
          <div className="page-enter">
            <section className="welcome">
              <div className="welcome-content">
                <span className="hero-pill">
                  <Sparkles size={12} />
                  {monitoring.monitoring
                    ? "MONITORING ACTIVE • LIVE PIPELINE"
                    : "SYSTEM READY • PHASE 7 COMPLETE"}
                </span>
                <h2>AegisSafe Surveillance Command</h2>
                <p>
                  Multi-model edge AI pipeline running YOLO11n + ByteTrack,
                  X3D-M Violence Detection, and YOLOv11 Fall Analysis.
                </p>
              </div>
              <div className="welcome-actions">
                {monitoring.monitoring ? (
                  <button
                    className="btn btn-danger"
                    disabled={busyAction}
                    onClick={handleStopMonitoring}
                  >
                    <Square size={14} /> Stop Monitoring
                  </button>
                ) : (
                  <button
                    className="btn btn-primary"
                    disabled={busyAction || !backendOnline}
                    onClick={() =>
                      DEMO_MODE
                        ? handleStartSource(
                            "video_file",
                            selectedVideo || "sample_demo_monitoring.mp4"
                          )
                        : handleStartSource("webcam", selectedCamera)
                    }
                  >
                    {DEMO_MODE ? (
                      <>
                        <Play size={14} /> Preview Sample Feed
                      </>
                    ) : (
                      <>
                        <Camera size={14} /> + Connect Camera
                      </>
                    )}
                  </button>
                )}
                <button
                  className="btn btn-secondary"
                  onClick={() => setActivePage("Video Analysis")}
                >
                  <Upload size={14} />{" "}
                  {DEMO_MODE ? "Sample Clips" : "Upload Video"}
                </button>
              </div>
            </section>

            <section className="stats">
              <StatCard
                index={0}
                tone={monitoring.monitoring ? "emerald" : "neutral"}
                badge={monitoring.monitoring ? "LIVE" : "IDLE"}
                icon={<Camera size={18} />}
                title="Camera Sources"
                value={monitoring.monitoring ? "1" : "0"}
                subtitle={
                  monitoring.monitoring
                    ? monitoring.source_type?.replace("_", " ")
                    : "No active cameras"
                }
              />
              <StatCard
                index={1}
                tone="amber"
                badge={detectionState.tracking_active ? "TRACKING" : "STANDBY"}
                icon={<Users size={18} />}
                title="People Detected"
                value={String(detectionState.people_count)}
                subtitle={
                  detectionState.tracking_active
                    ? `YOLO11n + ByteTrack (${detectionState.detection_fps} FPS)`
                    : "Waiting for video input"
                }
                sparkline={peopleSpark}
                sparkColor="#f59e0b"
              />
              <StatCard
                index={2}
                tone={incidentsState.active_count > 0 ? "alert" : "neutral"}
                pulse={incidentsState.active_count > 0}
                badge={incidentsState.active_count > 0 ? "ATTENTION" : "CLEAR"}
                icon={<AlertTriangle size={18} />}
                title="Active Incidents"
                value={String(incidentsState.active_count)}
                subtitle={`New: ${incidentsState.new_count} • Ack: ${incidentsState.acknowledged_count} • Alerts ${alertsStatus.alerts_enabled ? "ON" : "OFF"}`}
                sparkline={violenceSpark}
                sparkColor={
                  incidentsState.active_count > 0 ? "#ef4444" : "#f59e0b"
                }
              />
              <StatCard
                index={3}
                tone={DEMO_MODE ? "amber" : backendOnline ? "emerald" : "alert"}
                pulse={!DEMO_MODE && backendOnline}
                badge={
                  DEMO_MODE ? "DEMO" : backendOnline ? "ONLINE" : "OFFLINE"
                }
                icon={<Activity size={18} />}
                title="System Status"
                value={
                  DEMO_MODE ? "Demo Mode" : backendOnline ? "Online" : "Offline"
                }
                subtitle={
                  DEMO_MODE
                    ? "Static sample fixtures (No backend)"
                    : monitoring.monitoring
                      ? `Streaming (${monitoring.resolution || "--"})`
                      : "FastAPI + WebSocket"
                }
              />
            </section>

            <section className="content-grid">
              {renderLiveMonitorPanel(false)}

              <div className="panel system-panel">
                <div className="panel-header">
                  <h3>
                    <Cpu size={19} /> System Information
                  </h3>
                  <span className="mono-badge">
                    {system?.inference_device || "--"}
                  </span>
                </div>
                <div className="system-row">
                  <span>Backend</span>
                  <strong className="mono-val">
                    {backendOnline ? "Online" : "Offline"}
                  </strong>
                </div>
                <div className="system-row">
                  <span>GPU</span>
                  <strong className="mono-val">
                    {system?.gpu_name || "Checking..."}
                  </strong>
                </div>
                <div className="system-row">
                  <span>OpenCV / PyTorch</span>
                  <strong className="mono-val">
                    {system
                      ? `${system.opencv_version} / ${system.pytorch_version}`
                      : "--"}
                  </strong>
                </div>

                <HealthBar
                  label="CPU Load"
                  percent={systemHealth?.cpu?.percent ?? 0}
                  valueText={
                    systemHealth ? `${systemHealth.cpu.percent}%` : "--"
                  }
                />
                <HealthBar
                  label="System RAM"
                  percent={systemHealth?.ram?.percent ?? 0}
                  valueText={
                    systemHealth
                      ? `${Math.round(systemHealth.ram.used_mb)}/${Math.round(systemHealth.ram.total_mb)} MB (${systemHealth.ram.percent}%)`
                      : "--"
                  }
                />
                <HealthBar
                  label="GTX 1650 VRAM"
                  percent={vramPct}
                  valueText={
                    systemHealth?.gpu?.available
                      ? `${systemHealth.gpu.vram_allocated_mb}/${Math.round(systemHealth.gpu.vram_total_mb)} MB (${systemHealth.gpu.vram_free_mb} MB free)`
                      : "--"
                  }
                />
              </div>
            </section>

            <section className="content-grid bottom-grid">
              {renderTrackingPanel()}
              {renderSourceControls()}
            </section>

            <section className="content-grid bottom-grid">
              {renderViolencePanel()}
              <div className="panel modules-panel">
                <div className="panel-header">
                  <h3>AI & Video Modules</h3>
                </div>
                <ModuleRow
                  name="Video Acquisition Engine"
                  model="Webcam / IP Stream / Upload"
                  status={monitoring.monitoring ? "ACTIVE" : "READY"}
                />
                <ModuleRow
                  name="Person Detection"
                  model="YOLO11n"
                  status={detectionState.tracking_active ? "ACTIVE" : "READY"}
                />
                <ModuleRow
                  name="Person Tracking"
                  model="ByteTrack"
                  status={detectionState.tracking_active ? "ACTIVE" : "READY"}
                />
                <ModuleRow
                  name="Violence Detection"
                  model="Aleris X3D-M + ResNet18 ONNX"
                  status={
                    !violenceState.enabled
                      ? "DISABLED"
                      : violenceState.active
                        ? "ACTIVE"
                        : "READY"
                  }
                />
                <ModuleRow
                  name="Distress Analysis"
                  model="YOLOv11 Fall / Sitting / Standing"
                  status={
                    !distressState.enabled
                      ? "DISABLED"
                      : distressState.active
                        ? "ACTIVE"
                        : "READY"
                  }
                />
              </div>
            </section>

            <section className="content-grid bottom-grid">
              {renderDistressPanel()}
              <div className="panel">
                <div className="panel-header">
                  <h3>
                    <Bell size={19} /> Alert Validation & Recent Incidents
                  </h3>
                  <span
                    className={
                      alertsStatus.alerts_enabled
                        ? "status-pill normal"
                        : "status-pill buffering"
                    }
                  >
                    {alertsStatus.alerts_enabled ? "ALERTS ENABLED" : "ALERTS PAUSED"}
                  </span>
                </div>
                <div className="tracking-meta">
                  <span>
                    Violence Cooldown:{" "}
                    <strong>{alertsStatus.cooldown_remaining?.violence || 0}s</strong>
                  </span>
                  <span>
                    Fall Cooldown:{" "}
                    <strong>{alertsStatus.cooldown_remaining?.fall || 0}s</strong>
                  </span>
                  <span>
                    WebSocket:{" "}
                    <strong>
                      {DEMO_MODE
                        ? "Disabled (Demo)"
                        : wsConnected
                          ? "Connected"
                          : "Reconnecting"}
                    </strong>
                  </span>
                  <span>
                    Email:{" "}
                    <strong>{notificationSettings.email_enabled ? "ON" : "OFF"}</strong>
                  </span>
                  <span>
                    SMS:{" "}
                    <strong>{notificationSettings.sms_enabled ? "ON" : "OFF"}</strong>
                  </span>
                </div>
                {incidentsState.incidents.length === 0 ? (
                  <p className="helper-text">
                    No incidents recorded yet. Validated violence or fall alerts
                    will capture snapshots, save MP4 clips, and appear here.
                  </p>
                ) : (
                  <div className="recent-clips">
                    {incidentsState.incidents.slice(0, 4).map((inc) => (
                      <div key={inc.id} className="clip-row">
                        <span>
                          <strong>{inc.title}</strong> ({inc.confidence_pct.toFixed(1)}%)
                        </span>
                        <span className={`status-pill ${inc.status === "NEW" ? "alert" : inc.status === "ACKNOWLEDGED" ? "suspicious" : "normal"}`}>
                          {inc.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </div>
        )}

        {activePage === "Live Monitoring" && (
          <>
            <section className="content-grid">
              {renderLiveMonitorPanel(true)}
              {renderSourceControls()}
            </section>
            <section className="content-grid bottom-grid">
              {renderTrackingPanel()}
              {renderViolencePanel()}
            </section>
            <section className="content-grid bottom-grid">
              {renderDistressPanel()}
              <div className="panel">
                <div className="panel-header">
                  <h3>
                    <Bell size={19} /> Alert Validation & Recent Incidents
                  </h3>
                  <span
                    className={
                      alertsStatus.alerts_enabled
                        ? "status-pill normal"
                        : "status-pill buffering"
                    }
                  >
                    {alertsStatus.alerts_enabled ? "ALERTS ENABLED" : "ALERTS PAUSED"}
                  </span>
                </div>
                <div className="tracking-meta">
                  <span>
                    Violence Cooldown:{" "}
                    <strong>{alertsStatus.cooldown_remaining?.violence || 0}s</strong>
                  </span>
                  <span>
                    Fall Cooldown:{" "}
                    <strong>{alertsStatus.cooldown_remaining?.fall || 0}s</strong>
                  </span>
                  <span>
                    WebSocket:{" "}
                    <strong>
                      {DEMO_MODE
                        ? "Disabled (Demo)"
                        : wsConnected
                          ? "Connected"
                          : "Reconnecting"}
                    </strong>
                  </span>
                  <span>
                    Email:{" "}
                    <strong>{notificationSettings.email_enabled ? "ON" : "OFF"}</strong>
                  </span>
                  <span>
                    SMS:{" "}
                    <strong>{notificationSettings.sms_enabled ? "ON" : "OFF"}</strong>
                  </span>
                </div>
                {incidentsState.incidents.length === 0 ? (
                  <p className="helper-text">
                    No incidents recorded yet. Validated violence or fall alerts
                    will capture snapshots, save MP4 clips, and appear here.
                  </p>
                ) : (
                  <div className="recent-clips">
                    {incidentsState.incidents.slice(0, 4).map((inc) => (
                      <div key={inc.id} className="clip-row">
                        <span>
                          <strong>{inc.title}</strong> ({inc.confidence_pct.toFixed(1)}%)
                        </span>
                        <span className={`status-pill ${inc.status === "NEW" ? "alert" : inc.status === "ACKNOWLEDGED" ? "suspicious" : "normal"}`}>
                          {inc.status}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </>
        )}

        {activePage === "Video Analysis" && (
          <section className="content-grid">
            <div className="panel">
              <div className="panel-header">
                <h3>
                  <Film size={19} /> Uploaded & Sample Videos
                </h3>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={refreshUploads}
                >
                  <RefreshCw size={13} /> Refresh
                </button>
              </div>

              <div className="field-row">
                <label>Upload MP4, AVI, or MOV</label>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".mp4,.avi,.mov,video/mp4,video/x-msvideo,video/quicktime"
                  className="file-input"
                  disabled={DEMO_MODE}
                  onChange={handleFileUpload}
                />
                {DEMO_MODE && (
                  <p className="helper-text">
                    Video uploads are disabled in Recruiter Demo Mode. Play any
                    prepared sample clip below.
                  </p>
                )}
                {uploadProgress !== null && (
                  <div className="progress-bar">
                    <div
                      className="progress-fill"
                      style={{ width: `${uploadProgress}%` }}
                    />
                    <span>Uploading {uploadProgress}%</span>
                  </div>
                )}
              </div>

              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={loopVideo}
                  onChange={(e) => setLoopVideo(e.target.checked)}
                />
                Loop video playback
              </label>

              <div className="video-list">
                {uploads.length === 0 ? (
                  <p className="helper-text">
                    No videos uploaded yet. Upload an MP4, AVI, or MOV file to
                    test playback.
                  </p>
                ) : (
                  uploads.map((vid) => (
                    <div
                      key={`${vid.location}-${vid.filename}`}
                      className="video-list-item"
                    >
                      <div>
                        <strong>{vid.filename}</strong>
                        <p>
                          {formatBytes(vid.size_bytes)} • {vid.location}
                        </p>
                      </div>
                      <div className="inline-group">
                        <button
                          className="btn btn-primary btn-sm"
                          disabled={busyAction || !backendOnline}
                          onClick={() =>
                            handleStartSource("video_file", vid.filename)
                          }
                        >
                          <Play size={13} /> Play
                        </button>
                        {vid.location === "uploads" && (
                          <button
                            className="btn btn-danger btn-sm"
                            onClick={() => handleDeleteUpload(vid.filename)}
                            title="Delete uploaded video"
                          >
                            <Trash2 size={13} />
                          </button>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            {renderLiveMonitorPanel(false)}
          </section>
        )}

        {activePage === "Incident History" && (
          <section className="panel">
            <div className="panel-header">
              <h3>
                <AlertTriangle size={19} /> Incident History (SQLite + Evidence)
              </h3>
              <div className="inline-group">
                <select
                  className="input-control input-compact"
                  value={incidentFilterStatus}
                  onChange={(e) => setIncidentFilterStatus(e.target.value)}
                >
                  <option value="ALL">All Statuses</option>
                  <option value="NEW">NEW ({incidentsState.new_count})</option>
                  <option value="ACKNOWLEDGED">
                    ACKNOWLEDGED ({incidentsState.acknowledged_count})
                  </option>
                  <option value="RESOLVED">
                    RESOLVED ({incidentsState.resolved_count})
                  </option>
                </select>
                <select
                  className="input-control input-compact"
                  value={incidentFilterType}
                  onChange={(e) => setIncidentFilterType(e.target.value)}
                >
                  <option value="all">All Types</option>
                  <option value="violence">Violence</option>
                  <option value="fall">Fall / Distress</option>
                </select>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={refreshIncidents}
                >
                  <RefreshCw size={13} /> Refresh
                </button>
              </div>
            </div>

            <div className="tracking-meta">
              <span>
                Total: <strong>{incidentsState.total}</strong>
              </span>
              <span>
                New: <strong>{incidentsState.new_count}</strong>
              </span>
              <span>
                Acknowledged: <strong>{incidentsState.acknowledged_count}</strong>
              </span>
              <span>
                Resolved: <strong>{incidentsState.resolved_count}</strong>
              </span>
            </div>

            {incidentsState.incidents.length === 0 ? (
              <p className="helper-text">
                No incidents match the selected filters.
              </p>
            ) : (
              <div className="incident-list">
                {incidentsState.incidents.map((inc) => (
                  <div key={inc.id} className="incident-card">
                    <div className="incident-main">
                      <div className="incident-header">
                        <div>
                          <strong>
                            {inc.title} ({inc.incident_code})
                          </strong>
                          <p className="helper-text">
                            Type: {inc.incident_type.toUpperCase()} • Severity:{" "}
                            {inc.severity} • Confidence:{" "}
                            {inc.confidence_pct.toFixed(1)}% • People:{" "}
                            {inc.people_count}
                          </p>
                        </div>
                        <span
                          className={`status-pill ${
                            inc.status === "NEW"
                              ? "alert"
                              : inc.status === "ACKNOWLEDGED"
                                ? "suspicious"
                                : "normal"
                          }`}
                        >
                          {inc.status}
                        </span>
                      </div>

                      <p className="incident-desc">{inc.description}</p>
                      <p className="helper-text">
                        Source: {inc.source || "--"} • Created:{" "}
                        {new Date(inc.created_at).toLocaleString()}
                        {inc.acknowledged_at &&
                          ` • Ack: ${new Date(inc.acknowledged_at).toLocaleTimeString()}`}
                        {inc.resolved_at &&
                          ` • Resolved: ${new Date(inc.resolved_at).toLocaleTimeString()}`}
                      </p>
                      {inc.resolution_note && (
                        <p className="helper-text">
                          Resolution Note: {inc.resolution_note}
                        </p>
                      )}

                      <div className="incident-actions">
                        {inc.status === "NEW" && (
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => handleAcknowledgeIncident(inc.id)}
                          >
                            <Check size={13} /> Acknowledge
                          </button>
                        )}
                        {inc.status !== "RESOLVED" && (
                          <>
                            <input
                              type="text"
                              className="input-control input-compact"
                              placeholder="Optional resolution note..."
                              value={resolveNotes[inc.id] || ""}
                              onChange={(e) =>
                                setResolveNotes((prev) => ({
                                  ...prev,
                                  [inc.id]: e.target.value,
                                }))
                              }
                            />
                            <button
                              className="btn btn-primary btn-sm"
                              onClick={() => handleResolveIncident(inc.id)}
                            >
                              <CheckCircle2 size={13} /> Resolve
                            </button>
                          </>
                        )}
                        {(inc.snapshot_url || inc.video_url) && (
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => setSelectedEvidence(inc)}
                          >
                            <Eye size={13} /> View Evidence
                          </button>
                        )}
                        {inc.video_url && (
                          <a
                            href={getEvidenceUrl(inc.video_url, true)}
                            download
                            className="btn btn-secondary btn-sm"
                          >
                            <Download size={13} /> Download Clip
                          </a>
                        )}
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDeleteIncident(inc.id)}
                          title="Delete incident and evidence"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>

                    {inc.snapshot_url && (
                      <div className="incident-thumb">
                        <img
                          src={getEvidenceUrl(inc.snapshot_url)}
                          alt={inc.title}
                        />
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {activePage === "Analytics" && (
          <>
            <section className="stats">
              <StatCard
                tone="neutral"
                icon={<AlertTriangle size={18} />}
                title="Total Incidents"
                value={String(analytics.total_incidents)}
                subtitle={`Active: ${analytics.active_incidents}`}
              />
              <StatCard
                tone={analytics.by_type?.violence > 0 ? "alert" : "neutral"}
                icon={<ShieldAlert size={18} />}
                title="Violence Incidents"
                value={String(analytics.by_type?.violence || 0)}
                subtitle={`Critical: ${analytics.by_severity?.CRITICAL || 0}`}
              />
              <StatCard
                tone="neutral"
                icon={<PersonStanding size={18} />}
                title="Fall Incidents"
                value={String(analytics.by_type?.fall || 0)}
                subtitle={`Resolved: ${analytics.by_status?.RESOLVED || 0}`}
              />
              <StatCard
                tone="emerald"
                icon={<Bell size={18} />}
                title="Notifications Sent"
                value={String(analytics.notifications?.sent || 0)}
                subtitle={`Failed: ${analytics.notifications?.failed || 0}`}
              />
            </section>

            <section className="content-grid bottom-grid">
              <div className="panel">
                <div className="panel-header">
                  <h3>7-Day Incident Trend (Violence vs Fall)</h3>
                </div>
                <div className="chart-box">
                  <ResponsiveContainer width="100%" height={240}>
                    <BarChart data={analytics.daily_trend}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                      <XAxis dataKey="date" stroke="#a1a1aa" fontSize={11} />
                      <YAxis allowDecimals={false} stroke="#a1a1aa" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          background: "#121215",
                          border: "1px solid #27272a",
                          fontSize: "12px",
                        }}
                      />
                      <Legend />
                      <Bar dataKey="violence" name="Violence" fill="#ef4444" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="fall" name="Fall / Distress" fill="#f59e0b" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="panel">
                <div className="panel-header">
                  <h3>Live AI Telemetry (Recent Polls)</h3>
                </div>
                <div className="chart-box">
                  <ResponsiveContainer width="100%" height={240}>
                    <LineChart data={telemetryHistory}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                      <XAxis dataKey="time" stroke="#a1a1aa" fontSize={11} />
                      <YAxis stroke="#a1a1aa" fontSize={11} />
                      <Tooltip
                        contentStyle={{
                          background: "#121215",
                          border: "1px solid #27272a",
                          fontSize: "12px",
                        }}
                      />
                      <Legend />
                      <Line
                        type="monotone"
                        dataKey="violencePct"
                        name="Violence %"
                        stroke="#ef4444"
                        strokeWidth={2}
                        dot={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="people"
                        name="People"
                        stroke="#f59e0b"
                        strokeWidth={2}
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </section>

            <section className="panel">
              <div className="panel-header">
                <h3>
                  <HardDrive size={19} /> System Health & Model Telemetry
                </h3>
                <span className="status-pill normal">
                  {systemHealth?.gpu?.available ? "GPU READY" : "CPU MODE"}
                </span>
              </div>
              <div className="tracking-meta">
                <span>
                  CPU Usage:{" "}
                  <strong>
                    {systemHealth ? `${systemHealth.cpu.percent}% (${systemHealth.cpu.cores} cores)` : "--"}
                  </strong>
                </span>
                <span>
                  RAM:{" "}
                  <strong>
                    {systemHealth
                      ? `${Math.round(systemHealth.ram.used_mb)} / ${Math.round(systemHealth.ram.total_mb)} MB (${systemHealth.ram.percent}%)`
                      : "--"}
                  </strong>
                </span>
                <span>
                  GTX 1650 VRAM:{" "}
                  <strong>
                    {systemHealth?.gpu?.available
                      ? `${systemHealth.gpu.vram_allocated_mb} MB alloc / ${systemHealth.gpu.vram_free_mb} MB free`
                      : "--"}
                  </strong>
                </span>
                <span>
                  FPS (Stream / AI):{" "}
                  <strong>
                    {systemHealth
                      ? `${systemHealth.performance.stream_fps} / ${systemHealth.performance.detection_fps}`
                      : "--"}
                  </strong>
                </span>
              </div>
              {systemHealth?.models && (
                <div className="tracking-table-wrap">
                  <table className="tracking-table">
                    <thead>
                      <tr>
                        <th>Model</th>
                        <th>Role</th>
                        <th>Device / Runtime</th>
                        <th>Loaded</th>
                        <th>State</th>
                      </tr>
                    </thead>
                    <tbody>
                      {systemHealth.models.map((m) => (
                        <tr key={m.name}>
                          <td><strong>{m.name}</strong></td>
                          <td>{m.role}</td>
                          <td>{m.device}</td>
                          <td>{m.loaded ? "Yes" : "Lazy (On First Use)"}</td>
                          <td>
                            <span className={`status-pill ${m.active ? "normal" : m.enabled ? "buffering" : "suspicious"}`}>
                              {m.active ? "ACTIVE" : m.enabled ? "READY" : "DISABLED"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </>
        )}

        {activePage === "Settings" && (
          <>
            <section className="panel" style={{ marginBottom: "20px" }}>
              <div className="panel-header">
                <h3>Alert Validation & Threshold Settings</h3>
                <span className="status-pill normal">
                  {DEMO_MODE ? "READ-ONLY DEMO" : "SQLITE PERSISTED"}
                </span>
              </div>
              {DEMO_MODE && (
                <p className="helper-text" style={{ marginBottom: "12px" }}>
                  Disabled in Recruiter Demo Mode — threshold editing persists
                  only in Local Mode.
                </p>
              )}
              <form className="settings-form" onSubmit={handleSaveAlertSettings}>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={alertSettings.alerts_enabled}
                    onChange={(e) =>
                      setAlertSettings((s) => ({
                        ...s,
                        alerts_enabled: e.target.checked,
                      }))
                    }
                  />
                  Enable Alert Generation (Global Master Switch)
                </label>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={alertSettings.violence_enabled}
                    onChange={(e) =>
                      setAlertSettings((s) => ({
                        ...s,
                        violence_enabled: e.target.checked,
                      }))
                    }
                  />
                  Enable Violence Alerts
                </label>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={alertSettings.fall_enabled}
                    onChange={(e) =>
                      setAlertSettings((s) => ({
                        ...s,
                        fall_enabled: e.target.checked,
                      }))
                    }
                  />
                  Enable Fall / Prolonged Lying Alerts
                </label>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={alertSettings.require_person_presence}
                    onChange={(e) =>
                      setAlertSettings((s) => ({
                        ...s,
                        require_person_presence: e.target.checked,
                      }))
                    }
                  />
                  Require Person Presence Verification (YOLO11n Gate)
                </label>

                <div className="settings-grid">
                  <div className="field-row">
                    <label>Cooldown Seconds</label>
                    <input
                      type="number"
                      min="0"
                      max="3600"
                      step="1"
                      className="input-control"
                      value={alertSettings.cooldown_seconds}
                      onChange={(e) =>
                        setAlertSettings((s) => ({
                          ...s,
                          cooldown_seconds: Number(e.target.value),
                        }))
                      }
                    />
                  </div>
                  <div className="field-row">
                    <label>Required Consecutive Hits</label>
                    <input
                      type="number"
                      min="1"
                      max="20"
                      step="1"
                      className="input-control"
                      value={alertSettings.min_consecutive_hits}
                      onChange={(e) =>
                        setAlertSettings((s) => ({
                          ...s,
                          min_consecutive_hits: Number(e.target.value),
                        }))
                      }
                    />
                  </div>
                  <div className="field-row">
                    <label>Violence Confidence Threshold (0.10 – 0.99)</label>
                    <input
                      type="number"
                      min="0.1"
                      max="0.99"
                      step="0.05"
                      className="input-control"
                      value={alertSettings.violence_confidence_threshold}
                      onChange={(e) =>
                        setAlertSettings((s) => ({
                          ...s,
                          violence_confidence_threshold: Number(e.target.value),
                        }))
                      }
                    />
                  </div>
                  <div className="field-row">
                    <label>Fall Confidence Threshold (0.10 – 0.99)</label>
                    <input
                      type="number"
                      min="0.1"
                      max="0.99"
                      step="0.05"
                      className="input-control"
                      value={alertSettings.fall_confidence_threshold}
                      onChange={(e) =>
                        setAlertSettings((s) => ({
                          ...s,
                          fall_confidence_threshold: Number(e.target.value),
                        }))
                      }
                    />
                  </div>
                </div>

                <div className="action-row">
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={busyAction || !backendOnline || DEMO_MODE}
                  >
                    {DEMO_MODE
                      ? "Save Disabled in Demo Mode"
                      : "Save Alert Settings"}
                  </button>
                </div>
              </form>
            </section>

            <section className="panel" style={{ marginBottom: "20px" }}>
              <div className="panel-header">
                <h3>
                  <Bell size={19} /> Email (SMTP) & SMS (TextBee) Notifications
                </h3>
                <span className="status-pill normal">
                  {DEMO_MODE ? "READ-ONLY DEMO" : "PHASE 7"}
                </span>
              </div>
              {DEMO_MODE && (
                <p className="helper-text" style={{ marginBottom: "12px" }}>
                  Disabled in Recruiter Demo Mode — real SMTP emails, TextBee
                  SMS sending, and credential changes require Local Mode.
                </p>
              )}
              <form
                className="settings-form"
                onSubmit={handleSaveNotificationSettings}
              >
                <div className="settings-grid">
                  <div className="field-row">
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={notificationSettings.email_enabled}
                        onChange={(e) =>
                          setNotificationSettings((s) => ({
                            ...s,
                            email_enabled: e.target.checked,
                          }))
                        }
                      />
                      <Mail size={14} /> Enable SMTP Email Alerts
                    </label>
                    <label>SMTP Host</label>
                    <input
                      type="text"
                      className="input-control"
                      value={notificationSettings.smtp_host}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          smtp_host: e.target.value,
                        }))
                      }
                    />
                    <label>SMTP Port</label>
                    <input
                      type="number"
                      className="input-control"
                      value={notificationSettings.smtp_port}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          smtp_port: Number(e.target.value),
                        }))
                      }
                    />
                    <label>SMTP Username</label>
                    <input
                      type="text"
                      className="input-control"
                      value={notificationSettings.smtp_username}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          smtp_username: e.target.value,
                        }))
                      }
                    />
                    <label>SMTP Password / App Password</label>
                    <input
                      type="password"
                      className="input-control"
                      value={notificationSettings.smtp_password}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          smtp_password: e.target.value,
                        }))
                      }
                    />
                    <label>From Email</label>
                    <input
                      type="text"
                      className="input-control"
                      value={notificationSettings.email_from}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          email_from: e.target.value,
                        }))
                      }
                    />
                    <label>Email Recipients (comma-separated)</label>
                    <input
                      type="text"
                      className="input-control"
                      placeholder="security@example.com, admin@example.com"
                      value={notificationSettings.email_recipients}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          email_recipients: e.target.value,
                        }))
                      }
                    />
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={notificationSettings.use_tls}
                        onChange={(e) =>
                          setNotificationSettings((s) => ({
                            ...s,
                            use_tls: e.target.checked,
                          }))
                        }
                      />
                      Use STARTTLS
                    </label>
                  </div>

                  <div className="field-row">
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={notificationSettings.sms_enabled}
                        onChange={(e) =>
                          setNotificationSettings((s) => ({
                            ...s,
                            sms_enabled: e.target.checked,
                          }))
                        }
                      />
                      <MessageSquare size={14} /> Enable TextBee SMS Alerts
                    </label>
                    <label>TextBee Device ID</label>
                    <input
                      type="text"
                      className="input-control"
                      value={notificationSettings.textbee_device_id}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          textbee_device_id: e.target.value,
                        }))
                      }
                    />
                    <label>TextBee API Key</label>
                    <input
                      type="password"
                      className="input-control"
                      value={notificationSettings.textbee_api_key}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          textbee_api_key: e.target.value,
                        }))
                      }
                    />
                    <label>SMS Recipients (comma-separated, E.164)</label>
                    <input
                      type="text"
                      className="input-control"
                      placeholder="+919876543210"
                      value={notificationSettings.sms_recipients}
                      onChange={(e) =>
                        setNotificationSettings((s) => ({
                          ...s,
                          sms_recipients: e.target.value,
                        }))
                      }
                    />
                  </div>
                </div>

                <div className="action-row">
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={busyAction || !backendOnline || DEMO_MODE}
                  >
                    {DEMO_MODE
                      ? "Save Disabled in Demo Mode"
                      : "Save Notification Settings"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={busyAction || !backendOnline || DEMO_MODE}
                    onClick={() => handleTestNotification("email")}
                  >
                    <Mail size={14} />{" "}
                    {DEMO_MODE ? "Test Email (Disabled)" : "Send Test Email"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    disabled={busyAction || !backendOnline || DEMO_MODE}
                    onClick={() => handleTestNotification("sms")}
                  >
                    <MessageSquare size={14} />{" "}
                    {DEMO_MODE ? "Test SMS (Disabled)" : "Send Test SMS"}
                  </button>
                </div>
              </form>

              {notificationLogs.length > 0 && (
                <div className="recent-clips">
                  <h4>Recent Notification Delivery Logs</h4>
                  {notificationLogs.slice(0, 6).map((log) => (
                    <div key={log.id} className="clip-row">
                      <span>
                        <strong>{log.channel.toUpperCase()}</strong> →{" "}
                        {log.recipient} ({log.status})
                      </span>
                      <span>{log.detail}</span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        )}

        {selectedEvidence && (
          <div
            className="modal-backdrop"
            onClick={() => setSelectedEvidence(null)}
          >
            <div
              className="modal-card"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="panel-header">
                <h3>
                  Evidence — {selectedEvidence.title} (
                  {selectedEvidence.incident_code})
                </h3>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => setSelectedEvidence(null)}
                >
                  <X size={14} /> Close
                </button>
              </div>
              {selectedEvidence.snapshot_url && (
                <img
                  src={getEvidenceUrl(selectedEvidence.snapshot_url)}
                  alt={selectedEvidence.title}
                  className="modal-snapshot"
                />
              )}
              {selectedEvidence.video_url && (
                <video
                  controls
                  src={getEvidenceUrl(selectedEvidence.video_url)}
                  className="modal-video"
                />
              )}
              <div className="action-row" style={{ marginTop: "12px" }}>
                {selectedEvidence.snapshot_url && (
                  <a
                    href={getEvidenceUrl(selectedEvidence.snapshot_url, true)}
                    download
                    className="btn btn-secondary btn-sm"
                  >
                    <Download size={13} /> Download Snapshot
                  </a>
                )}
                {selectedEvidence.video_url && (
                  <a
                    href={getEvidenceUrl(selectedEvidence.video_url, true)}
                    download
                    className="btn btn-primary btn-sm"
                  >
                    <Download size={13} /> Download MP4 Clip
                  </a>
                )}
              </div>
            </div>
          </div>
        )}

        {cmdOpen && (
          <div className="modal-backdrop" onClick={() => setCmdOpen(false)}>
            <div
              className="cmd-modal"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="cmd-input-wrap">
                <Search size={16} />
                <input
                  ref={cmdInputRef}
                  type="text"
                  className="cmd-input"
                  placeholder="Type a page or action (e.g., Incident History, Start Webcam)..."
                  value={cmdQuery}
                  onChange={(e) => {
                    setCmdQuery(e.target.value);
                    setCmdIndex(0);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "ArrowDown") {
                      e.preventDefault();
                      setCmdIndex((idx) =>
                        filteredCommands.length
                          ? (idx + 1) % filteredCommands.length
                          : 0
                      );
                    } else if (e.key === "ArrowUp") {
                      e.preventDefault();
                      setCmdIndex((idx) =>
                        filteredCommands.length
                          ? (idx - 1 + filteredCommands.length) %
                            filteredCommands.length
                          : 0
                      );
                    } else if (e.key === "Enter") {
                      e.preventDefault();
                      runCommand(filteredCommands[cmdIndex]);
                    }
                  }}
                />
                <kbd>ESC</kbd>
              </div>
              <div className="cmd-list">
                {filteredCommands.length === 0 ? (
                  <p className="cmd-empty">No matching commands.</p>
                ) : (
                  filteredCommands.map((cmd, idx) => (
                    <button
                      key={cmd.id}
                      className={
                        idx === cmdIndex ? "cmd-item active" : "cmd-item"
                      }
                      onMouseEnter={() => setCmdIndex(idx)}
                      onClick={() => runCommand(cmd)}
                    >
                      <span>{cmd.label}</span>
                      <span className="cmd-hint">{cmd.hint}</span>
                    </button>
                  ))
                )}
              </div>
            </div>
          </div>
        )}

        <footer>AegisSafe © 2026 | AI-Based Safety Monitoring</footer>
      </main>
    </div>
  );
}

function MiniSparkline({ data = [], color = "#38bdf8" }) {
  const values = data.length >= 2 ? data : [0, 0];
  const width = 120;
  const height = 28;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const points = values.map((val, idx) => {
    const x = (idx / (values.length - 1)) * width;
    const y = height - ((val - min) / span) * (height - 6) - 3;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const linePath = `M ${points.join(" L ")}`;
  const areaPath = `${linePath} L ${width},${height} L 0,${height} Z`;

  return (
    <svg
      className="sparkline"
      viewBox={`0 0 ${width} ${height}`}
      preserveAspectRatio="none"
    >
      <path d={areaPath} fill={color} fillOpacity="0.14" />
      <path
        d={linePath}
        fill="none"
        stroke={color}
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function HealthBar({ label, percent, valueText }) {
  const clamped = Math.max(0, Math.min(100, Number(percent) || 0));
  const level =
    clamped >= 85 ? "danger" : clamped >= 65 ? "warn" : "healthy";

  return (
    <div className="health-bar-row">
      <div className="health-bar-head">
        <span>{label}</span>
        <strong className="mono-val">{valueText}</strong>
      </div>
      <div className="health-bar-track">
        <div
          className={`health-bar-fill ${level}`}
          style={{ width: `${clamped}%` }}
        />
      </div>
    </div>
  );
}

function StatCard({
  icon,
  title,
  value,
  subtitle,
  tone = "cyan",
  badge,
  pulse = false,
  sparkline,
  sparkColor = "#38bdf8",
  index = 0,
}) {
  return (
    <div
      className={`stat-card tone-${tone}`}
      style={{ animationDelay: `${index * 60}ms` }}
    >
      <div className="stat-top">
        <div className={`stat-icon tone-${tone}`}>{icon}</div>
        {badge && (
          <span className={`stat-badge tone-${tone}`}>
            {pulse && (
              <span
                className={`pulse-dot ${tone === "alert" ? "rose" : "emerald"}`}
              />
            )}
            {badge}
          </span>
        )}
      </div>
      <p>{title}</p>
      <h2 className="tabular-nums">{value}</h2>
      {sparkline && <MiniSparkline data={sparkline} color={sparkColor} />}
      <span>{subtitle}</span>
    </div>
  );
}

function ModuleRow({ name, model, status }) {
  return (
    <div className="module-row">
      <div>
        <strong>{name}</strong>
        <p>{model}</p>
      </div>
      <span
        className={
          status === "ACTIVE" || status === "READY"
            ? "module-status ready"
            : "module-status"
        }
      >
        {status}
      </span>
    </div>
  );
}

export default App;
