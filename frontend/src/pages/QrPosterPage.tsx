import { useEffect, useState } from 'react'
import QRCode from 'qrcode'
import { Printer, Search } from 'lucide-react'
import { Button, Card, Input } from '@/components/ui'

export function QrPosterPage() {
  const [buildingName, setBuildingName] = useState('Main Library')
  const [qrDataUrl, setQrDataUrl] = useState<string>('')

  const targetUrl =
    typeof window !== 'undefined'
      ? `${window.location.origin}/report?type=found`
      : 'https://campus-lost-found.vercel.app/report?type=found'

  useEffect(() => {
    QRCode.toDataURL(targetUrl, {
      width: 320,
      margin: 2,
      color: { dark: '#0F172A', light: '#FFFFFF' },
    })
      .then(setQrDataUrl)
      .catch(() => setQrDataUrl(''))
  }, [targetUrl])

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4 print:hidden">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-ink">Printable QR Poster</h1>
          <p className="text-sm text-muted">
            Post near campus desks so finders can scan and log a found item in seconds.
          </p>
        </div>
        <Button leftIcon={<Printer className="h-4 w-4" />} onClick={() => window.print()}>
          Print poster
        </Button>
      </div>

      <div className="print:hidden">
        <Input
          label="Campus building label (optional)"
          value={buildingName}
          onChange={(e) => setBuildingName(e.target.value)}
        />
      </div>

      <Card padding="lg" className="flex flex-col items-center gap-6 border-2 text-center print:border-0 print:shadow-none">
        <div className="inline-flex items-center gap-2 rounded-full bg-primary-soft px-4 py-1.5 text-sm font-semibold text-primary-text">
          <Search className="h-4 w-4" aria-hidden="true" />
          Lost &amp; Found Detective
        </div>

        <h2 className="text-3xl font-bold tracking-tight text-ink sm:text-4xl">
          Found something in {buildingName || 'campus'}?
        </h2>

        <p className="max-w-md text-base text-muted">
          Scan this QR code to snap a quick photo and report it. Our AI matches it privately with
          the owner&apos;s report.
        </p>

        {qrDataUrl ? (
          <img
            src={qrDataUrl}
            alt="QR code linking to Report Found Item"
            className="h-64 w-64 rounded-[var(--radius-card)] border border-border bg-white p-3"
          />
        ) : null}

        <p className="font-mono text-xs text-muted">{targetUrl}</p>
      </Card>
    </div>
  )
}
