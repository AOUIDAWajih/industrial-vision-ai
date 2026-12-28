import { type ImgHTMLAttributes, useLayoutEffect, useRef } from 'react'

interface BlobImageProps extends Omit<ImgHTMLAttributes<HTMLImageElement>, 'src'> {
  blob: Blob
  alt: string
}

/** Shows a file or a downloaded picture. Its temporary address is released with the component. */
export function BlobImage({ blob, alt, ...props }: BlobImageProps) {
  const image = useRef<HTMLImageElement>(null)
  useLayoutEffect(() => {
    const url = URL.createObjectURL(blob)
    if (image.current) image.current.src = url
    return () => URL.revokeObjectURL(url)
  }, [blob])
  return <img ref={image} alt={alt} {...props} />
}
