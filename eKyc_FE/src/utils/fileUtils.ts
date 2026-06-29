/**
 * Convert a File to a base64 data URL string (e.g. "data:image/png;base64,...").
 * Use the result as-is or strip the data URL prefix if the backend expects raw base64.
 */
export function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const result = reader.result;
      if (typeof result === "string") {
        // Backend often expects raw base64; strip "data:image/...;base64," if present
        const base64 = result.includes(",") ? result.split(",", 2)[1] ?? result : result;
        resolve(base64);
      } else {
        reject(new Error("FileReader did not return a string"));
      }
    };
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}
