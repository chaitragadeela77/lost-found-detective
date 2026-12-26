import { useEffect, useId, useRef, useState } from 'react'
import type { ChangeEvent, DragEvent } from 'react'
import { Camera, ImagePlus, Loader2, X } from 'lucide-react'
import { cn } from '@/lib/cn'
import { compressAndStripImage } from '@/lib/imageCompression'

const DEFAULT_ALLOWED_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const DEFAULT_MAX_SIZE_MB = 5
const DEFAULT_MAX_FILES = 3

export interface ImageUploaderProps {
  files: File[]
  onChange: (files: File[]) => void
  label?: string
  hint?: string
  maxFiles?: number
  maxSizeMb?: number
  acceptedTypes?: string[]
  disabled?: boolean
  required?: boolean
  error?: string
}

interface PreviewEntry {
  key: string
  file: File
  url: string
}

export function ImageUploader({
  files,
  onChange,
  label = 'Photos',
  hint,
  maxFiles = DEFAULT_MAX_FILES,
  maxSizeMb = DEFAULT_MAX_SIZE_MB,
  acceptedTypes = DEFAULT_ALLOWED_TYPES,
  disabled = false,
  required = false,
  error: externalError,
}: ImageUploaderProps) {
  const inputId = useId()
  const cameraInputId = useId()
  const hintId = `${inputId}-hint`
  const errorId = `${inputId}-error`
  const inputRef = useRef<HTMLInputElement>(null)
  const cameraInputRef = useRef<HTMLInputElement>(null)
  const [isDragging, setIsDragging] = useState(false)
  const [compressing, setCompressing] = useState(false)
  const [internalError, setInternalError] = useState<string | null>(null)
  const [previews, setPreviews] = useState<PreviewEntry[]>([])

  const displayError = externalError ?? internalError

  useEffect(() => {
    const entries: PreviewEntry[] = files.map((file, idx) => ({
      key: `${file.name}-${file.size}-${file.lastModified}-${idx}`,
      file,
      url: URL.createObjectURL(file),
    }))
    setPreviews(entries)

    return () => {
      entries.forEach((entry) => URL.revokeObjectURL(entry.url))
    }
  }, [files])

  const maxBytes = maxSizeMb * 1024 * 1024

  const processFiles = async (incomingList: FileList | File[]) => {
    if (disabled || compressing) return
    setInternalError(null)

    const incoming = Array.from(incomingList)
    if (incoming.length === 0) return

    const availableSlots = maxFiles - files.length
    if (availableSlots <= 0) {
      setInternalError(`You can upload up to ${maxFiles} photos.`)
      return
    }

    const candidates = incoming.slice(0, availableSlots)
    if (incoming.length > availableSlots) {
      setInternalError(`Only ${maxFiles} photos are allowed; extra files were skipped.`)
    }

    const processed: File[] = []
    setCompressing(true)
    try {
      for (const file of candidates) {
        if (!acceptedTypes.includes(file.type)) {
          setInternalError(`"${file.name}" is not a supported image type (JPEG, PNG, or WebP).`)
          continue
        }
        try {
          const compressed = await compressAndStripImage(file)
          if (compressed.size > maxBytes) {
            setInternalError(`"${file.name}" exceeds the ${maxSizeMb} MB limit even after compression.`)
            continue
          }
          processed.push(compressed)
        } catch {
          setInternalError(`Could not process "${file.name}". Please try another photo.`)
        }
      }
    } finally {
      setCompressing(false)
    }

    if (processed.length > 0) {
      onChange([...files, ...processed])
    }
  }

  const handleInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    if (event.target.files) {
      void processFiles(event.target.files)
      event.target.value = ''
    }
  }

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    if (!disabled) setIsDragging(true)
  }

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setIsDragging(false)
  }

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    setIsDragging(false)
    if (event.dataTransfer.files) {
      void processFiles(event.dataTransfer.files)
    }
  }

  const handleRemove = (index: number) => {
    setInternalError(null)
    onChange(files.filter((_, i) => i !== index))
  }

  const isFull = files.length >= maxFiles
  const formatHint =
    hint ??
    `Up to ${maxFiles} photos · Compressed & location metadata stripped automatically · Max ${maxSizeMb} MB`

  return (
    <div className="flex w-full flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={inputId} className="text-sm font-medium text-ink">
          {label}
          {required ? (
            <span className="ml-1 text-danger-text" aria-hidden="true">
              *
            </span>
          ) : null}
        </label>
        <span className="text-xs text-muted">
          {files.length}/{maxFiles}
        </span>
      </div>

      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={cn(
          'relative flex flex-col items-center justify-center rounded-[var(--radius-card)] border-2 border-dashed px-6 py-8 text-center transition-colors duration-150',
          isDragging
            ? 'border-primary bg-primary-soft'
            : displayError
              ? 'border-danger bg-surface'
              : 'border-border-strong bg-surface hover:border-primary/60',
          (disabled || isFull) && 'opacity-65',
        )}
      >
        <input
          ref={inputRef}
          id={inputId}
          type="file"
          accept={acceptedTypes.join(',')}
          multiple={maxFiles > 1}
          disabled={disabled || isFull || compressing}
          aria-describedby={displayError ? `${errorId} ${hintId}` : hintId}
          aria-invalid={displayError ? true : undefined}
          onChange={handleInputChange}
          className="sr-only"
        />

        <input
          ref={cameraInputRef}
          id={cameraInputId}
          type="file"
          accept={acceptedTypes.join(',')}
          capture="environment"
          disabled={disabled || isFull || compressing}
          onChange={handleInputChange}
          className="sr-only"
        />

        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-surface-subtle text-muted">
          {compressing ? (
            <Loader2 className="h-6 w-6 animate-spin" aria-hidden="true" />
          ) : (
            <ImagePlus className="h-6 w-6" aria-hidden="true" />
          )}
        </div>

        <p className="mt-4 text-sm font-medium text-ink">
          {compressing ? (
            'Compressing and stripping location metadata...'
          ) : isFull ? (
            `Maximum of ${maxFiles} photos added`
          ) : (
            <>
              <button
                type="button"
                disabled={disabled}
                onClick={() => inputRef.current?.click()}
                className="cursor-pointer font-semibold text-primary-text underline-offset-4 hover:underline"
              >
                Choose from gallery
              </button>{' '}
              or drag and drop
            </>
          )}
        </p>

        {!isFull && !compressing ? (
          <button
            type="button"
            disabled={disabled}
            onClick={() => cameraInputRef.current?.click()}
            className="mt-3 inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-[var(--radius-control)] border border-border-strong bg-surface-subtle px-3 py-1.5 text-xs font-medium text-ink transition-colors hover:bg-surface"
          >
            <Camera className="h-3.5 w-3.5" aria-hidden="true" />
            Take photo with camera
          </button>
        ) : null}

        <p id={hintId} className="mt-2 text-xs text-muted">
          {formatHint}
        </p>
      </div>

      {displayError ? (
        <p id={errorId} role="alert" className="text-sm text-danger-text">
          {displayError}
        </p>
      ) : null}

      {previews.length > 0 ? (
        <ul className="mt-2 grid grid-cols-3 gap-3" aria-label="Selected photos">
          {previews.map((entry, idx) => (
            <li
              key={entry.key}
              className="group relative aspect-square overflow-hidden rounded-[var(--radius-control)] border border-border bg-surface-subtle"
            >
              <img
                src={entry.url}
                alt={`Preview of ${entry.file.name}`}
                className="h-full w-full object-cover"
              />
              <button
                type="button"
                onClick={() => handleRemove(idx)}
                aria-label={`Remove ${entry.file.name}`}
                className="absolute top-1.5 right-1.5 inline-flex h-7 w-7 cursor-pointer items-center justify-center rounded-full bg-slate-900/75 text-white transition-colors hover:bg-slate-900"
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  )
}
