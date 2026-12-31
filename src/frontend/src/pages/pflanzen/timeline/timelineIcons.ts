import type SvgIcon from '@mui/material/SvgIcon';
import AutoAwesomeIcon from '@mui/icons-material/AutoAwesome';
import BiotechIcon from '@mui/icons-material/Biotech';
import BugReportIcon from '@mui/icons-material/BugReport';
import ContentCutIcon from '@mui/icons-material/ContentCut';
import EmojiEventsIcon from '@mui/icons-material/EmojiEvents';
import FileUploadIcon from '@mui/icons-material/FileUpload';
import HelpOutlineIcon from '@mui/icons-material/HelpOutlined';
import HistoryIcon from '@mui/icons-material/History';
import HomeIcon from '@mui/icons-material/Home';
import LocalFloristIcon from '@mui/icons-material/LocalFlorist';
import MenuBookIcon from '@mui/icons-material/MenuBook';
import OpacityIcon from '@mui/icons-material/Opacity';
import PersonIcon from '@mui/icons-material/Person';
import PhotoCameraIcon from '@mui/icons-material/PhotoCamera';
import RemoveCircleIcon from '@mui/icons-material/RemoveCircle';
import ScienceIcon from '@mui/icons-material/Science';
import SensorsIcon from '@mui/icons-material/Sensors';
import SettingsIcon from '@mui/icons-material/Settings';
import SpaIcon from '@mui/icons-material/Spa';
import StraightenIcon from '@mui/icons-material/Straighten';
import SwapHorizIcon from '@mui/icons-material/SwapHoriz';
import TaskAltIcon from '@mui/icons-material/TaskAlt';
import WarningAmberIcon from '@mui/icons-material/WarningAmber';
import YardIcon from '@mui/icons-material/Yard';
import type { EventOrigin, PlantEventType } from '@/api/types';

type Icon = typeof SvgIcon;

export const EVENT_ICONS: Record<PlantEventType, Icon> = {
  planted: YardIcon,
  phase_changed: HistoryIcon,
  watered: OpacityIcon,
  fertilized: ScienceIcon,
  care_done: TaskAltIcon,
  repotted: YardIcon,
  pruned: ContentCutIcon,
  moved: SwapHorizIcon,
  new_leaf: SpaIcon,
  flower: LocalFloristIcon,
  fruit: LocalFloristIcon,
  recovered: SpaIcon,
  milestone: EmojiEventsIcon,
  measurement: StraightenIcon,
  photo_added: PhotoCameraIcon,
  journal_entry: MenuBookIcon,
  problem_noted: WarningAmberIcon,
  pest_detected: BugReportIcon,
  disease_detected: BiotechIcon,
  treatment_applied: BugReportIcon,
  harvested: SpaIcon,
  propagated: ContentCutIcon,
  removed: RemoveCircleIcon,
};

export const ORIGIN_ICONS: Record<EventOrigin, Icon> = {
  user: PersonIcon,
  system: SettingsIcon,
  sensor: SensorsIcon,
  home_assistant: HomeIcon,
  automation: SettingsIcon,
  ai: AutoAwesomeIcon,
  import: FileUploadIcon,
  backfill: HistoryIcon,
  unknown: HelpOutlineIcon,
};
