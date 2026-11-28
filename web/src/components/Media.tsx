import { useEffect, useState } from "react";
import { fetchMediaBlobUrl } from "../api";

export function MediaAudio({ src, label }: { src: string | null | undefined; label?: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!src) return;
    let revoked = false;
    let blobUrl: string | null = null;
    setError(null);
    fetchMediaBlobUrl(src)
      .then((u) => {
        blobUrl = u;
        if (revoked) URL.revokeObjectURL(u);
        else setUrl(u);
      })
      .catch((e: Error) => !revoked && setError(e.message));
    return () => {
      revoked = true;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      setUrl(null);
    };
  }, [src]);

  if (!src) return null;
  if (error) return <p className="muted small">{error}</p>;
  if (!url) return <p className="muted small">Loading recording…</p>;
  return <audio controls src={url} aria-label={label ?? "Recording"} className="audio" />;
}
