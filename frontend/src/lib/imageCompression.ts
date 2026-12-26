const MAX_DIMENSION = 1280
const JPEG_QUALITY = 0.82

/**
 * Compress an image in the browser via Canvas.
 * Re-encoding through <canvas> automatically strips all EXIF and GPS location metadata.
 */
export async function compressAndStripImage(file: File): Promise<File> {
  const bitmap = await createImageBitmap(file)
  try {
    const scale = Math.min(1, MAX_DIMENSION / Math.max(bitmap.width, bitmap.height))
    const width = Math.max(1, Math.round(bitmap.width * scale))
    const height = Math.max(1, Math.round(bitmap.height * scale))

    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height

    const ctx = canvas.getContext('2d')
    if (!ctx) {
      throw new Error('Could not initialize canvas context for image compression.')
    }

    ctx.drawImage(bitmap, 0, 0, width, height)

    const outputType = file.type === 'image/webp' ? 'image/webp' : 'image/jpeg'
    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob(resolve, outputType, JPEG_QUALITY),
    )

    if (!blob) {
      throw new Error('Image compression failed.')
    }

    const baseName = file.name.replace(/\.[^.]+$/, '') || 'photo'
    const ext = outputType === 'image/webp' ? 'webp' : 'jpg'
    return new File([blob], `${baseName}.${ext}`, {
      type: outputType,
      lastModified: Date.now(),
    })
  } finally {
    bitmap.close()
  }
}
