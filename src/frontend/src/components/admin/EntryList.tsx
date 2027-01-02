import Box from '@mui/material/Box';

/** The entries an import names, one per line; long names wrap. */
export default function EntryList({
  lines,
  monospace = false,
}: {
  lines: readonly string[];
  monospace?: boolean;
}) {
  return (
    <Box
      component="ul"
      sx={{
        m: 0,
        mt: 0.5,
        pl: 2.5,
        overflowWrap: 'anywhere',
        ...(monospace && { fontFamily: 'monospace' }),
      }}
    >
      {lines.map((line, index) => (
        <li key={`${index}-${line}`}>{line}</li>
      ))}
    </Box>
  );
}
