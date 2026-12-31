import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import Box from '@mui/material/Box';
import Chip from '@mui/material/Chip';
import ErrorOutlineIcon from '@mui/icons-material/ErrorOutlined';
import { formatDate } from '@/utils/formatting';
import { dueDayOf } from '@/utils/calendarDay';

const URGENCY = {
  overdue: {
    labelKey: 'dashboard.widgets.shared.overdue',
    color: 'error',
    icon: <ErrorOutlineIcon />,
  },
  due_today: { labelKey: 'dashboard.widgets.shared.dueToday', color: 'warning', icon: undefined },
  upcoming: { labelKey: 'dashboard.widgets.shared.upcoming', color: 'default', icon: undefined },
} as const;

/** One due thing in a widget: what it is, how urgent, since or until when, and what can be done about it. */
export default function DueRow({
  testId,
  urgency,
  dueDate,
  media,
  actions,
  children,
}: {
  testId: string;
  urgency: keyof typeof URGENCY;
  dueDate: string | null;
  media?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const { t } = useTranslation();
  const { labelKey, color, icon } = URGENCY[urgency];
  return (
    <Box
      component="li"
      data-testid={testId}
      sx={{ py: 1, borderBottom: 1, borderColor: 'divider', '&:last-of-type': { borderBottom: 0 } }}
    >
      <Box sx={{ display: 'flex', gap: 1, alignItems: 'center' }}>
        {media}
        <Box sx={{ flexGrow: 1, minWidth: 0 }}>{children}</Box>
      </Box>
      <Box sx={{ display: 'flex', flexWrap: 'wrap', gap: 1, alignItems: 'center', mt: 0.5 }}>
        <Chip
          size="small"
          variant="outlined"
          color={color}
          icon={icon}
          label={[t(labelKey), ...(dueDate ? [formatDate(dueDayOf(dueDate))] : [])].join(' · ')}
        />
        {actions && (
          <Box
            sx={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'flex-end',
              columnGap: 1,
              ml: 'auto',
            }}
          >
            {actions}
          </Box>
        )}
      </Box>
    </Box>
  );
}
