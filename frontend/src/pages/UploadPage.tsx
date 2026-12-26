import { useEffect, useRef, useState, type DragEvent } from "react";
import { CheckCircle2, CloudUpload, FileAudio, FileImage, FileVideo } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { api } from "../lib/api";

export function UploadPage() {
  const { token, role } = useAuth();
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [lat, setLat] = useState("19.0728");
  const [lng, setLng] = useState("72.8826");
  const [note, setNote] = useState("");
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [doneIncidentId, setDoneIncidentId] = useState<string | null>(null);
  const [uploadedImageUrl, setUploadedImageUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const lowerName = file?.name.toLowerCase() ?? "";
  const isVideo = lowerName.endsWith(".mp4");
  const isImage =
    lowerName.endsWith(".jpg") ||
    lowerName.endsWith(".jpeg") ||
    lowerName.endsWith(".png") ||
    lowerName.endsWith(".webp");

  useEffect(() => {
    if (!file || !isImage) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file, isImage]);

  function selectFile(picked: File) {
    setFile(picked);
    setError(null);
    setStatus(null);
    setDoneIncidentId(null);
    setUploadedImageUrl(null);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped) selectFile(dropped);
  }

  async function handleUpload() {
    if (!token || !file) return;
    setBusy(true);
    setError(null);
    setStatus("Uploading evidence...");
    setProgress(25);
    setDoneIncidentId(null);
    setUploadedImageUrl(null);

    try {
      if (isImage) {
        const res = await api.ingestImage(token, file, Number(lat), Number(lng), note);
        setProgress(100);
        setStatus("Image uploaded to Cloudinary and attached to incident.");
        setUploadedImageUrl(res.image_url);
        if (res.incident?.id) setDoneIncidentId(res.incident.id);
      } else if (isVideo) {
        const res = await api.ingestVideo(token, file, Number(lat), Number(lng));
        setProgress(55);
        setStatus(`Video queued (job ${res.job_id.slice(0, 8)}...). Polling...`);
        for (let i = 0; i < 30; i += 1) {
          await new Promise((r) => window.setTimeout(r, 2000));
          const job = await api.getJob(token, res.job_id);
          if (job.status === "done") {
            setProgress(100);
            setStatus("Video processing complete!");
            const inc = job.result?.incident as { id?: string } | undefined;
            if (inc?.id) setDoneIncidentId(inc.id);
            break;
          }
          if (job.status === "failed") {
            throw new Error(job.error || "Video processing failed.");
          }
        }
      } else {
        const res = await api.ingestAudio(token, file);
        setProgress(100);
        setStatus("Audio evidence processed and fused.");
        if (res.incident?.id) setDoneIncidentId(res.incident.id);
      }
    } catch (err) {
      setProgress(0);
      setStatus(null);
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5">
      <h1 className="text-2xl font-extrabold text-white">Upload Evidence</h1>
      <div className="grid gap-5 md:grid-cols-2">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          onClick={() => inputRef.current?.click()}
          className={`glass-panel flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed p-10 text-center transition ${
            dragging ? "border-[#4da3ff] bg-[#1c6fe8]/10" : "border-slate-700 hover:border-slate-500"
          }`}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".wav,.mp3,.mp4,.jpg,.jpeg,.png,.webp"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) selectFile(f);
            }}
          />
          <CloudUpload className="mb-3 h-12 w-12 text-[#4da3ff]" />
          <p className="text-sm font-bold text-white">Drag &amp; drop files here</p>
          <p className="mt-1 text-xs text-slate-400">or click to browse</p>
          <p className="mt-3 text-[11px] text-slate-500">
            Supports: Images (.jpg/.png/.webp ≤10 MB), Audio (.wav/.mp3 ≤15 MB), Video (.mp4 ≤100 MB)
          </p>
        </div>

        <div className="glass-panel flex flex-col justify-between gap-4 rounded-2xl p-6">
          <div className="space-y-3">
            <h2 className="text-sm font-bold text-white">Upload Progress</h2>
            {file ? (
              <div className="space-y-3">
                <div className="flex items-center gap-3 rounded-xl border border-slate-800 bg-[#0b1526] p-3">
                  {isImage ? (
                    <FileImage className="h-6 w-6 text-[#1ddc97]" />
                  ) : isVideo ? (
                    <FileVideo className="h-6 w-6 text-[#f5b841]" />
                  ) : (
                    <FileAudio className="h-6 w-6 text-[#4da3ff]" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="truncate text-xs font-semibold text-white">{file.name}</div>
                    <div className="text-[11px] text-slate-400">
                      {(file.size / (1024 * 1024)).toFixed(2)} MB
                    </div>
                  </div>
                </div>
                {(uploadedImageUrl || previewUrl) && (
                  <img
                    src={uploadedImageUrl || previewUrl || ""}
                    alt="Evidence preview"
                    className="h-36 w-full rounded-xl border border-slate-700 object-cover"
                  />
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-400">
                Select an image, audio, or video file to upload.
              </p>
            )}

            {(isVideo || isImage) && (
              <div className="space-y-2">
                <div className="grid grid-cols-2 gap-2">
                  <input
                    value={lat}
                    onChange={(e) => setLat(e.target.value)}
                    placeholder="Latitude"
                    className="rounded-lg border border-slate-700 bg-[#060d18] px-3 py-2 text-xs text-white"
                  />
                  <input
                    value={lng}
                    onChange={(e) => setLng(e.target.value)}
                    placeholder="Longitude"
                    className="rounded-lg border border-slate-700 bg-[#060d18] px-3 py-2 text-xs text-white"
                  />
                </div>
                {isImage && (
                  <input
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Short caption / note (optional)"
                    className="w-full rounded-lg border border-slate-700 bg-[#060d18] px-3 py-2 text-xs text-white"
                  />
                )}
              </div>
            )}

            {progress > 0 && (
              <div className="space-y-1">
                <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full rounded-full bg-[#1c6fe8] transition-all"
                    style={{ width: `${progress}%` }}
                  />
                </div>
                <div className="text-right text-[11px] text-slate-400">{progress}%</div>
              </div>
            )}

            {status && (
              <div className="flex items-center gap-2 rounded-xl border border-[#1ddc97]/40 bg-[#1ddc97]/10 p-3 text-xs text-[#1ddc97]">
                <CheckCircle2 className="h-4 w-4 shrink-0" /> {status}
              </div>
            )}
            {error && (
              <div className="rounded-xl border border-[#ff505d]/40 bg-[#ff505d]/10 p-3 text-xs text-[#ff505d]">
                {error}
              </div>
            )}
          </div>

          <div className="flex gap-2">
            <button
              disabled={!file || busy || role !== "commander"}
              onClick={() => void handleUpload()}
              className="flex-1 rounded-lg bg-[#1c6fe8] py-2.5 text-xs font-bold text-white hover:bg-[#4da3ff] disabled:opacity-50"
            >
              {busy ? "Processing..." : isImage ? "Upload Image" : "Upload & Analyze"}
            </button>
            {doneIncidentId && (
              <button
                onClick={() => navigate(`/incidents/${doneIncidentId}`)}
                className="rounded-lg bg-[#f5b841] px-4 py-2.5 text-xs font-bold text-slate-950 hover:bg-[#ffd166]"
              >
                View Incident →
              </button>
            )}
          </div>
          {role !== "commander" && (
            <p className="text-[11px] text-[#ffd166]">
              Commander role required to upload evidence.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
