import { useCallback, useEffect, useState } from "react";
import { ExternalLink, Image as ImageIcon, Lock, RefreshCw, Sparkles } from "lucide-react";
import { api, getBackendUrl } from "../api/client";
import type { Project, VisualCollection, VisualProvider } from "../types";

interface VisualsPanelProps {
  project: Project;
}

export function VisualsPanel({ project }: VisualsPanelProps) {
  const [collection, setCollection] = useState<VisualCollection | null>(null);
  const [providers, setProviders] = useState<VisualProvider[]>(["wikimedia", "openverse"]);
  const [sourcing, setSourcing] = useState(false);
  const [replacingSceneId, setReplacingSceneId] = useState<string | null>(null);
  const [queries, setQueries] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);

  const loadVisuals = useCallback(async () => {
    try {
      const data = await api.listVisuals(project.id);
      setCollection(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load visuals.");
    }
  }, [project.id]);

  useEffect(() => {
    void loadVisuals();
  }, [loadVisuals]);

  const toggleProvider = (provider: VisualProvider) => {
    setProviders((prev) =>
      prev.includes(provider)
        ? prev.length > 1
          ? prev.filter((p) => p !== provider)
          : prev
        : [...prev, provider]
    );
  };

  const handleSourceAll = async () => {
    setSourcing(true);
    setError(null);
    try {
      const result = await api.sourceVisuals(project.id, providers, true);
      setCollection(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Visual sourcing failed.");
    } finally {
      setSourcing(false);
    }
  };

  const handleReplace = async (sceneId: string, forceGraphic: boolean) => {
    setReplacingSceneId(sceneId);
    setError(null);
    try {
      await api.replaceSceneVisual(project.id, sceneId, {
        query: queries[sceneId] || "",
        providers,
        force_graphic: forceGraphic,
      });
      await loadVisuals();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to replace scene visual.");
    } finally {
      setReplacingSceneId(null);
    }
  };

  return (
    <div>
      {!project.script_approved && (
        <div className="alert warn" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Lock size={16} />
          <span>
            <strong>Approval Required:</strong> Approve the script before sourcing visuals.
          </span>
        </div>
      )}

      {error && <div className="alert error">{error}</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <h2 className="section-title">Open-License Visual Sourcing</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input
              type="checkbox"
              checked={providers.includes("wikimedia")}
              onChange={() => toggleProvider("wikimedia")}
            />
            Wikimedia Commons (CC / Public Domain)
          </label>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input
              type="checkbox"
              checked={providers.includes("openverse")}
              onChange={() => toggleProvider("openverse")}
            />
            Openverse (Creative Commons)
          </label>
          <button
            className="btn btn-primary"
            onClick={() => void handleSourceAll()}
            disabled={sourcing || !project.script_approved}
          >
            <ImageIcon size={15} />
            {sourcing
              ? "Sourcing Scene Visuals..."
              : collection && collection.assets.length > 0
              ? "Re-source All Scenes"
              : "Source Visuals for All Scenes"}
          </button>
        </div>
        <p className="muted" style={{ margin: "10px 0 0", fontSize: 12 }}>
          Only openly licensed media is accepted. Scenes without a matching free image automatically
          receive a clean locally generated graphic matched to your aspect ratio.
        </p>
      </div>

      {collection?.warnings && collection.warnings.length > 0 && (
        <div className="alert warn">
          <strong>Visual Notes:</strong>
          <ul style={{ margin: "6px 0 0 18px", padding: 0 }}>
            {collection.warnings.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </div>
      )}

      {collection && collection.assets.length > 0 && (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fill, minmax(310px, 1fr))",
            gap: 16,
          }}
        >
          {collection.assets.map((asset) => {
            const imgUrl = `${getBackendUrl()}${asset.preview_url}?t=${encodeURIComponent(
              asset.created_at
            )}`;
            return (
              <div key={asset.id} className="card" style={{ padding: 14 }}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: 10,
                  }}
                >
                  <strong style={{ fontSize: 14 }}>
                    Scene {asset.scene_index ?? "-"}: {asset.scene_heading}
                  </strong>
                  <span className={`badge ${asset.media_type === "image" ? "ok" : "shorts"}`}>
                    {asset.license_name}
                  </span>
                </div>

                <div
                  style={{
                    width: "100%",
                    height: 185,
                    borderRadius: 8,
                    overflow: "hidden",
                    background: "#0b0e14",
                    border: "1px solid var(--border)",
                    marginBottom: 10,
                    display: "grid",
                    placeItems: "center",
                  }}
                >
                  <img
                    src={imgUrl}
                    alt={asset.scene_heading}
                    style={{ width: "100%", height: "100%", objectFit: "cover" }}
                  />
                </div>

                <div className="muted" style={{ fontSize: 12, marginBottom: 8, lineHeight: 1.4 }}>
                  <strong>Author:</strong> {asset.author} ({asset.source_provider})
                  {asset.source_url.startsWith("http") && (
                    <>
                      {" • "}
                      <a
                        className="source-link"
                        href={asset.source_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Source <ExternalLink size={11} style={{ display: "inline" }} />
                      </a>
                    </>
                  )}
                </div>

                {asset.scene_id && (
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <input
                      className="input"
                      style={{ padding: "7px 10px", fontSize: 12 }}
                      placeholder="Custom search query for this scene..."
                      value={queries[asset.scene_id] || ""}
                      onChange={(e) =>
                        setQueries((prev) => ({
                          ...prev,
                          [asset.scene_id!]: e.target.value,
                        }))
                      }
                    />
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        className="btn btn-secondary"
                        style={{ flex: 1, padding: "6px 10px", fontSize: 12 }}
                        disabled={replacingSceneId !== null}
                        onClick={() => void handleReplace(asset.scene_id!, false)}
                      >
                        <RefreshCw size={12} />
                        {replacingSceneId === asset.scene_id ? "Updating..." : "Search Replace"}
                      </button>
                      <button
                        className="btn btn-secondary"
                        style={{ padding: "6px 10px", fontSize: 12 }}
                        disabled={replacingSceneId !== null}
                        onClick={() => void handleReplace(asset.scene_id!, true)}
                      >
                        <Sparkles size={12} />
                        Graphic
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
