import Button, { type ButtonProps } from '@mui/material/Button';
import RequiresConnectivity from '@/components/common/RequiresConnectivity';
import { useOnlineStatus } from '@/hooks/useOnlineStatus';

/** A button whose action only the server can do: without a connection it is locked and says why (UI-NFR-012). */
export default function ServerButton(props: ButtonProps) {
  const online = useOnlineStatus();
  return (
    <RequiresConnectivity offline={!online} showReason>
      <Button {...props} />
    </RequiresConnectivity>
  );
}
