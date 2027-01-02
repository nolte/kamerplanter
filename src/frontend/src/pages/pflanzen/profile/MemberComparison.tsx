import Box from '@mui/material/Box';
import type { PhotoPair } from '@/api/types';
import AuthImage from '@/components/common/AuthImage';
import PhotoComparison from '@/components/plantProfile/PhotoComparison';

/** The comparison for the garden itself; its photos need the sign-in. */
export default function MemberComparison({ pair }: { pair: PhotoPair }) {
  return (
    <PhotoComparison
      pair={pair}
      photoOf={(photo) => (
        <Box sx={{ aspectRatio: '3 / 4', borderRadius: 1, overflow: 'hidden' }}>
          <AuthImage uri={photo.member_photo_url} alt={photo.alt_text} />
        </Box>
      )}
    />
  );
}
