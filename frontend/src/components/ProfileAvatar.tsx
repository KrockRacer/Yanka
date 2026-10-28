import { useState } from 'react'

type Props = {
  name: string
  email?: string | null
  photoURL?: string | null
  className?: string
}

export default function ProfileAvatar({ name, email, photoURL, className = '' }: Props) {
  const [failedUrl, setFailedUrl] = useState<string | null>(null)
  const initial = (name || email || 'Я').trim().slice(0, 1).toUpperCase()
  const showPhoto = Boolean(photoURL && failedUrl !== photoURL)

  return (
    <span className={`account-avatar profile-avatar ${className}`.trim()}>
      {showPhoto && photoURL ? (
        <img
          src={photoURL}
          alt=""
          referrerPolicy="no-referrer"
          onError={() => setFailedUrl(photoURL)}
        />
      ) : (
        <span aria-hidden="true">{initial}</span>
      )}
    </span>
  )
}
