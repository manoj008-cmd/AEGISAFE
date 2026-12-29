// Stateful in-browser fixtures for Recruiter Demo Mode (no backend required).

const today = new Date();
const isoDaysAgo = (daysAgo, hh = 14, mm = 20) => {
  const d = new Date(today);
  d.setDate(d.getDate() - daysAgo);
  d.setHours(hh, mm, 12, 0);
  return d.toISOString();
};

const dateKeyDaysAgo = (daysAgo) => {
  const d = new Date(today);
  d.setDate(d.getDate() - daysAgo);
  return d.toISOString().slice(0, 10);
};

const INITIAL_INCIDENTS = [
  {
    id: 101,
    incident_code: "DEMO-INC-001",
    incident_type: "violence",
    title: "Violence Detected (Sample)",
    severity: "CRITICAL",
    status: "NEW",
    confidence: 0.924,
    confidence_pct: 92.4,
    people_count: 2,
    source: "Demo Corridor Feed #1",
    source_type: "video_file",
    description:
      "Sample demonstration incident: sustained physical altercation across 3 consecutive clips (92.4% confidence, 2 tracked persons).",
    validation: {
      rule: "violence",
      consecutive_hits: 3,
      required_hits: 3,
      person_presence_verified: true,
    },
    snapshot_filename: "demo_violence_snap.jpg",
    video_filename: "demo_violence_clip.mp4",
    snapshot_url: "/demo/demo_violence_snap.jpg",
    video_url: "/demo/demo_violence_clip.mp4",
    created_at: isoDaysAgo(0, 15, 31),
    updated_at: isoDaysAgo(0, 15, 31),
    acknowledged_at: null,
    resolved_at: null,
    resolution_note: null,
  },
  {
    id: 102,
    incident_code: "DEMO-INC-002",
    incident_type: "fall",
    title: "Prolonged Lying on Ground (Sample)",
    severity: "CRITICAL",
    status: "NEW",
    confidence: 0.896,
    confidence_pct: 89.6,
    people_count: 1,
    source: "Demo Lobby Camera #2",
    source_type: "video_file",
    description:
      "Sample demonstration incident: Fallen posture persisted for 4.8s with 1 tracked subject.",
    validation: {
      rule: "fall",
      distress_status: "PROLONGED_LYING",
      consecutive_hits: 6,
      fallen_duration_sec: 4.8,
      person_presence_verified: true,
    },
    snapshot_filename: "demo_fall_snap.jpg",
    video_filename: "demo_fall_clip.mp4",
    snapshot_url: "/demo/demo_fall_snap.jpg",
    video_url: "/demo/demo_fall_clip.mp4",
    created_at: isoDaysAgo(0, 14, 48),
    updated_at: isoDaysAgo(0, 14, 48),
    acknowledged_at: null,
    resolved_at: null,
    resolution_note: null,
  },
  {
    id: 103,
    incident_code: "DEMO-INC-003",
    incident_type: "fall",
    title: "Person Fall Detected (Sample)",
    severity: "HIGH",
    status: "ACKNOWLEDGED",
    confidence: 0.841,
    confidence_pct: 84.1,
    people_count: 1,
    source: "demo_fall_sample.mp4",
    source_type: "video_file",
    description:
      "Sample demonstration incident: Fall confirmed after 3 consecutive YOLOv11 Fallen posture frames.",
    validation: {
      rule: "fall",
      distress_status: "FALL_DETECTED",
      consecutive_hits: 3,
      fallen_duration_sec: 1.5,
      person_presence_verified: true,
    },
    snapshot_filename: "demo_fall_snap.jpg",
    video_filename: "demo_fall_clip.mp4",
    snapshot_url: "/demo/demo_fall_snap.jpg",
    video_url: "/demo/demo_fall_clip.mp4",
    created_at: isoDaysAgo(1, 11, 15),
    updated_at: isoDaysAgo(1, 11, 18),
    acknowledged_at: isoDaysAgo(1, 11, 18),
    resolved_at: null,
    resolution_note: null,
  },
  {
    id: 104,
    incident_code: "DEMO-INC-004",
    incident_type: "violence",
    title: "Violence Detected (Sample)",
    severity: "HIGH",
    status: "RESOLVED",
    confidence: 0.785,
    confidence_pct: 78.5,
    people_count: 2,
    source: "Demo Entrance Feed",
    source_type: "video_file",
    description:
      "Sample historical demonstration incident resolved by operator.",
    validation: {
      rule: "violence",
      consecutive_hits: 3,
      required_hits: 3,
      person_presence_verified: true,
    },
    snapshot_filename: "demo_violence_snap.jpg",
    video_filename: "demo_violence_clip.mp4",
    snapshot_url: "/demo/demo_violence_snap.jpg",
    video_url: "/demo/demo_violence_clip.mp4",
    created_at: isoDaysAgo(2, 16, 5),
    updated_at: isoDaysAgo(2, 16, 12),
    acknowledged_at: isoDaysAgo(2, 16, 8),
    resolved_at: isoDaysAgo(2, 16, 12),
    resolution_note: "Reviewed sample incident in recruiter demonstration.",
  },
];

const DEMO_SAMPLE_VIDEOS = [
  {
    filename: "demo_corridor_normal.mp4",
    location: "sample_demo",
    size_bytes: 1843200,
    modified_at: isoDaysAgo(0, 12, 0),
    preview_image: "/demo/live_demo_preview.jpg",
    scenario: "normal",
  },
  {
    filename: "demo_violence_sample.mp4",
    location: "sample_demo",
    size_bytes: 2150400,
    modified_at: isoDaysAgo(0, 12, 5),
    preview_image: "/demo/demo_violence_snap.jpg",
    scenario: "violence",
  },
  {
    filename: "demo_fall_sample.mp4",
    location: "sample_demo",
    size_bytes: 1966080,
    modified_at: isoDaysAgo(0, 12, 10),
    preview_image: "/demo/demo_fall_snap.jpg",
    scenario: "fall",
  },
];

const demoState = {
  monitoring: true,
  activeVideo: "demo_corridor_normal.mp4",
  scenario: "normal",
  overlayEnabled: true,
  violenceEnabled: true,
  distressEnabled: true,
  incidents: INITIAL_INCIDENTS.map((item) => ({ ...item })),
};

const DEMO_ALERT_SETTINGS = {
  alerts_enabled: true,
  violence_enabled: true,
  fall_enabled: true,
  cooldown_seconds: 20,
  violence_confidence_threshold: 0.7,
  fall_confidence_threshold: 0.5,
  min_consecutive_hits: 3,
  require_person_presence: true,
};

const DEMO_NOTIFICATION_SETTINGS = {
  email_enabled: true,
  smtp_host: "smtp.example.com",
  smtp_port: 587,
  smtp_username: "demo-alerts@example.com",
  smtp_password: "",
  smtp_password_set: false,
  email_from: "demo-alerts@example.com",
  email_recipients: "security-team@example.com",
  use_tls: true,
  sms_enabled: true,
  textbee_api_key: "",
  textbee_api_key_set: false,
  textbee_device_id: "demo-gateway-01",
  sms_recipients: "+15550100199",
};

const DEMO_NOTIFICATION_LOGS = [
  {
    id: 1,
    incident_id: 101,
    channel: "email",
    recipient: "security-team@example.com",
    status: "SENT (DEMO)",
    detail: "Sample notification record (no real email dispatched in demo mode)",
    created_at: isoDaysAgo(0, 15, 31),
  },
  {
    id: 2,
    incident_id: 101,
    channel: "sms",
    recipient: "+15550100199",
    status: "SENT (DEMO)",
    detail: "Sample TextBee SMS record (no real SMS dispatched in demo mode)",
    created_at: isoDaysAgo(0, 15, 31),
  },
];

function computeCounts() {
  const newCount = demoState.incidents.filter((i) => i.status === "NEW").length;
  const ackCount = demoState.incidents.filter((i) => i.status === "ACKNOWLEDGED").length;
  const resCount = demoState.incidents.filter((i) => i.status === "RESOLVED").length;
  return {
    total: demoState.incidents.length,
    active_count: newCount + ackCount,
    new_count: newCount,
    acknowledged_count: ackCount,
    resolved_count: resCount,
  };
}

export const demoApi = {
  async getSystemInfo() {
    return {
      project: "AegisSafe (Recruiter Demo)",
      backend: "Static Demo Fixtures",
      opencv_version: "4.13.0 (Demo)",
      pytorch_version: "2.14.0+cu126 (Demo)",
      gpu_available: true,
      gpu_name: "NVIDIA GeForce GTX 1650 (Demo Profile)",
      inference_device: "cuda:0 (sample)",
    };
  },

  async getMonitoringStatus() {
    const counts = computeCounts();
    return {
      monitoring: demoState.monitoring,
      status: demoState.monitoring ? "streaming" : "idle",
      source: demoState.monitoring ? `${demoState.activeVideo} (Sample)` : null,
      source_type: demoState.monitoring ? "video_file" : null,
      loop_video: true,
      resolution: demoState.monitoring ? "640x360" : null,
      fps: demoState.monitoring ? 24.0 : 0,
      source_fps: 24.0,
      frames_captured: demoState.monitoring ? 742 : 0,
      buffer_size: demoState.monitoring ? 30 : 0,
      buffer_capacity: 30,
      uptime_seconds: demoState.monitoring ? 42.0 : 0,
      people_count: demoState.monitoring ? (demoState.scenario === "fall" ? 1 : 2) : 0,
      tracking_active: demoState.monitoring && demoState.overlayEnabled,
      active_incidents: counts.active_count,
      message: demoState.monitoring
        ? "Recruiter Demo — showing prepared sample output"
        : "Demo stream paused",
      error: null,
    };
  },

  async getDetections() {
    const active = demoState.monitoring && demoState.overlayEnabled;
    let detections = [];
    if (active) {
      if (demoState.scenario === "fall") {
        detections = [
          {
            track_id: 1,
            label: "Person 1",
            confidence: 0.896,
            confidence_pct: 89.6,
            bbox: [231, 246, 387, 298],
          },
        ];
      } else if (demoState.scenario === "violence") {
        detections = [
          {
            track_id: 1,
            label: "Person 1",
            confidence: 0.954,
            confidence_pct: 95.4,
            bbox: [240, 150, 296, 300],
          },
          {
            track_id: 2,
            label: "Person 2",
            confidence: 0.921,
            confidence_pct: 92.1,
            bbox: [310, 154, 366, 304],
          },
        ];
      } else {
        detections = [
          {
            track_id: 1,
            label: "Person 1",
            confidence: 0.942,
            confidence_pct: 94.2,
            bbox: [210, 150, 266, 300],
          },
          {
            track_id: 2,
            label: "Person 2",
            confidence: 0.918,
            confidence_pct: 91.8,
            bbox: [365, 160, 421, 310],
          },
        ];
      }
    }

    return {
      enabled: demoState.overlayEnabled,
      tracking_active: active,
      detection_model: "YOLO11n (Sample)",
      tracker: "ByteTrack (Sample)",
      device: "cuda:0 (demo)",
      model_loaded: true,
      people_count: detections.length,
      detections,
      inference_ms: active ? 21.4 : 0,
      detection_fps: active ? 24.0 : 0,
      frames_processed: active ? 620 : 0,
      error: null,
    };
  },

  async toggleDetections(enabled) {
    demoState.overlayEnabled = Boolean(enabled);
    return this.getDetections();
  },

  async getViolenceStatus() {
    const active = demoState.monitoring && demoState.violenceEnabled;
    const isViolence = active && demoState.scenario === "violence";
    const status = !demoState.violenceEnabled
      ? "DISABLED"
      : !demoState.monitoring
        ? "IDLE"
        : isViolence
          ? "VIOLENCE_CONFIRMED"
          : "NORMAL";

    return {
      enabled: demoState.violenceEnabled,
      active,
      status,
      alert_active: isViolence,
      model_name: "Aleris Violence Detector (X3D-M + ResNet18)",
      model_repo: "mostafaalazzaly/aleris-violence-detector-x3d-resnet18",
      architecture: "X3D-M + ResNet18 Fusion (ONNX)",
      license: "Apache-2.0",
      runtime: "ONNX Runtime (Demo Sample)",
      violent_probability: isViolence ? 0.924 : 0.124,
      violent_pct: isViolence ? 92.4 : 12.4,
      non_violent_probability: isViolence ? 0.076 : 0.876,
      smoothed_probability: isViolence ? 0.892 : 0.142,
      smoothed_pct: isViolence ? 89.2 : 14.2,
      predicted_label: isViolence ? "Violent" : "Non-Violent",
      consecutive_hits: isViolence ? 3 : 0,
      required_hits: 3,
      threshold: 0.7,
      inference_ms: active ? 304.2 : 0,
      clips_evaluated: active ? 18 : 0,
      scene_gate: active ? "active (demo sample)" : "idle",
      recent_predictions: active
        ? [
            {
              timestamp: Date.now() / 1000 - 2,
              predicted_label: isViolence ? "Violent" : "Non-Violent",
              violent_pct: isViolence ? 92.4 : 12.4,
              smoothed_pct: isViolence ? 89.2 : 14.2,
              inference_ms: 304.2,
            },
            {
              timestamp: Date.now() / 1000 - 4,
              predicted_label: isViolence ? "Violent" : "Non-Violent",
              violent_pct: isViolence ? 88.1 : 15.8,
              smoothed_pct: isViolence ? 86.5 : 14.9,
              inference_ms: 308.6,
            },
          ]
        : [],
    };
  },

  async toggleViolence(enabled) {
    demoState.violenceEnabled = Boolean(enabled);
    return this.getViolenceStatus();
  },

  async getDistressStatus() {
    const active = demoState.monitoring && demoState.distressEnabled;
    const isFall = active && demoState.scenario === "fall";
    const status = !demoState.distressEnabled
      ? "DISABLED"
      : !demoState.monitoring
        ? "IDLE"
        : isFall
          ? "PROLONGED_LYING"
          : "NORMAL";

    return {
      enabled: demoState.distressEnabled,
      active,
      status,
      alert_active: isFall,
      action_summary: isFall
        ? "Person lying on ground (sample demonstration)"
        : "Normal posture (Standing)",
      model_name: "Human Fall Detection (YOLOv11)",
      device: "cuda:0 (demo)",
      supported_classes: ["Fallen", "Sitting", "Standing"],
      fallen_count: isFall ? 1 : 0,
      sitting_count: 0,
      standing_count: !active ? 0 : isFall ? 0 : 2,
      max_fallen_confidence: isFall ? 0.896 : 0.0,
      max_fallen_pct: isFall ? 89.6 : 0.0,
      consecutive_hits: isFall ? 6 : 0,
      required_hits: 3,
      fallen_duration_sec: isFall ? 4.8 : 0.0,
      postures: !active
        ? []
        : isFall
          ? [
              {
                class_id: 0,
                label: "Fallen",
                confidence_pct: 89.6,
                person_label: "Person 1",
              },
            ]
          : [
              {
                class_id: 2,
                label: "Standing",
                confidence_pct: 93.8,
                person_label: "Person 1",
              },
              {
                class_id: 2,
                label: "Standing",
                confidence_pct: 91.2,
                person_label: "Person 2",
              },
            ],
      inference_ms: active ? 21.5 : 0,
      checks_evaluated: active ? 36 : 0,
      scene_gate: active ? "active (demo sample)" : "idle",
      recent_events: isFall
        ? [
            {
              timestamp: Date.now() / 1000 - 1,
              status: "PROLONGED_LYING",
              fallen_count: 1,
              max_fallen_pct: 89.6,
              duration_sec: 4.8,
            },
          ]
        : [],
    };
  },

  async toggleDistress(enabled) {
    demoState.distressEnabled = Boolean(enabled);
    return this.getDistressStatus();
  },

  async getIncidents(params = {}) {
    const counts = computeCounts();
    let list = [...demoState.incidents];
    if (params.status && params.status !== "ALL") {
      list = list.filter((i) => i.status === params.status.toUpperCase());
    }
    if (params.incident_type && params.incident_type !== "all") {
      list = list.filter(
        (i) => i.incident_type === params.incident_type.toLowerCase()
      );
    }
    return {
      ...counts,
      incidents: list,
    };
  },

  async acknowledgeIncident(incidentId) {
    const target = demoState.incidents.find((i) => i.id === incidentId);
    if (!target) throw new Error("Sample incident not found");
    if (target.status === "RESOLVED") {
      throw new Error("Resolved incidents cannot be moved back to ACKNOWLEDGED");
    }
    const now = new Date().toISOString();
    target.status = "ACKNOWLEDGED";
    target.acknowledged_at = target.acknowledged_at || now;
    target.updated_at = now;
    return { ...target };
  },

  async resolveIncident(incidentId, note = "") {
    const target = demoState.incidents.find((i) => i.id === incidentId);
    if (!target) throw new Error("Sample incident not found");
    const now = new Date().toISOString();
    target.status = "RESOLVED";
    target.acknowledged_at = target.acknowledged_at || now;
    target.resolved_at = target.resolved_at || now;
    target.resolution_note = note ? note.trim() : "Resolved in Recruiter Demo";
    target.updated_at = now;
    return { ...target };
  },

  async deleteIncident(incidentId) {
    demoState.incidents = demoState.incidents.filter((i) => i.id !== incidentId);
    return { deleted: incidentId };
  },

  async getAlertsStatus() {
    return {
      active: demoState.monitoring,
      alerts_enabled: true,
      violence_enabled: true,
      fall_enabled: true,
      cooldown_seconds: 20,
      cooldown_remaining: { violence: 0, fall: 0 },
    };
  },

  async getAlertSettings() {
    return { ...DEMO_ALERT_SETTINGS };
  },

  async updateAlertSettings() {
    throw new Error(
      "Settings are read-only in Recruiter Demo Mode. Run locally to edit SQLite thresholds."
    );
  },

  async getNotificationSettings() {
    return { ...DEMO_NOTIFICATION_SETTINGS };
  },

  async updateNotificationSettings() {
    throw new Error(
      "Notification settings are read-only in Recruiter Demo Mode."
    );
  },

  async testNotification(channel) {
    return {
      sent: false,
      channel,
      detail: `Disabled in Recruiter Demo Mode — no real ${channel.toUpperCase()} messages are sent.`,
    };
  },

  async getNotificationLogs() {
    return [...DEMO_NOTIFICATION_LOGS];
  },

  async getAnalyticsSummary(days = 7) {
    const counts = computeCounts();
    const vioCount = demoState.incidents.filter(
      (i) => i.incident_type === "violence"
    ).length;
    const fallCount = demoState.incidents.filter(
      (i) => i.incident_type === "fall"
    ).length;
    const critCount = demoState.incidents.filter(
      (i) => i.severity === "CRITICAL"
    ).length;

    const trend = [];
    for (let i = days - 1; i >= 0; i--) {
      const date = dateKeyDaysAgo(i);
      if (i === 0) {
        trend.push({ date, violence: 1, fall: 1, total: 2 });
      } else if (i === 1) {
        trend.push({ date, violence: 0, fall: 1, total: 1 });
      } else if (i === 2) {
        trend.push({ date, violence: 1, fall: 0, total: 1 });
      } else {
        trend.push({ date, violence: 0, fall: 0, total: 0 });
      }
    }

    return {
      total_incidents: counts.total,
      active_incidents: counts.active_count,
      by_type: { violence: vioCount, fall: fallCount },
      by_severity: {
        CRITICAL: critCount,
        HIGH: counts.total - critCount,
        MEDIUM: 0,
      },
      by_status: {
        NEW: counts.new_count,
        ACKNOWLEDGED: counts.acknowledged_count,
        RESOLVED: counts.resolved_count,
      },
      daily_trend: trend,
      notifications: { sent: 2, failed: 0 },
    };
  },

  async getSystemHealth() {
    return {
      cpu: { percent: 18.4, cores: 8 },
      ram: { used_mb: 4120, total_mb: 7860, percent: 52.4 },
      gpu: {
        available: true,
        name: "NVIDIA GeForce GTX 1650 (Demo Profile)",
        vram_allocated_mb: 42.1,
        vram_peak_mb: 53.8,
        vram_free_mb: 3206.8,
        vram_total_mb: 4095.7,
      },
      performance: {
        monitoring: demoState.monitoring,
        stream_fps: demoState.monitoring ? 24.0 : 0,
        detection_fps: demoState.monitoring ? 24.0 : 0,
      },
      models: [
        {
          name: "YOLO11n + ByteTrack",
          role: "Person Detection & Tracking",
          device: "cuda:0 (Demo Sample)",
          loaded: true,
          active: demoState.monitoring && demoState.overlayEnabled,
          enabled: demoState.overlayEnabled,
        },
        {
          name: "Aleris Violence Detector (X3D-M + ResNet18)",
          role: "Violence Detection",
          device: "ONNX Runtime CPU (Demo Sample)",
          loaded: true,
          active: demoState.monitoring && demoState.violenceEnabled,
          enabled: demoState.violenceEnabled,
        },
        {
          name: "Human Fall Detection (YOLOv11)",
          role: "Fall & Posture Analysis",
          device: "cuda:0 (Demo Sample)",
          loaded: true,
          active: demoState.monitoring && demoState.distressEnabled,
          enabled: demoState.distressEnabled,
        },
      ],
    };
  },

  async listCameras() {
    return [];
  },

  async listUploads() {
    return DEMO_SAMPLE_VIDEOS.map((v) => ({ ...v }));
  },

  async uploadVideo() {
    throw new Error(
      "File uploads are disabled in Recruiter Demo Mode. Select one of the prepared sample videos below."
    );
  },

  async deleteUpload() {
    throw new Error("Sample demo videos cannot be deleted in Demo Mode.");
  },

  async startMonitoring(payload) {
    if (payload.source_type === "webcam") {
      throw new Error(
        "Live laptop webcam is only available in Local Mode. Select a prepared sample video to preview in Demo Mode."
      );
    }
    if (payload.source_type === "ip_camera") {
      throw new Error(
        "Live IP/RTSP streams require the local FastAPI backend (Local Mode)."
      );
    }
    const found =
      DEMO_SAMPLE_VIDEOS.find((v) => v.filename === payload.source) ||
      DEMO_SAMPLE_VIDEOS[0];
    demoState.monitoring = true;
    demoState.activeVideo = found.filename;
    demoState.scenario = found.scenario;
    return this.getMonitoringStatus();
  },

  async stopMonitoring() {
    demoState.monitoring = false;
    return this.getMonitoringStatus();
  },

  getStreamUrl(nonce = 0) {
    const found =
      DEMO_SAMPLE_VIDEOS.find((v) => v.filename === demoState.activeVideo) ||
      DEMO_SAMPLE_VIDEOS[0];
    return `${found.preview_image}?demo=${nonce}`;
  },

  getSnapshotUrl(nonce = 0) {
    return this.getStreamUrl(nonce);
  },

  getEvidenceUrl(relativePath) {
    return relativePath || null;
  },
};
