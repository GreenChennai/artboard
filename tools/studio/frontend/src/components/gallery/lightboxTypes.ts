import type { NormBox, NormMove, NormPin } from '../../lib/annotations';

export type AnnTool = 'off' | 'pin' | 'box' | 'move';

export type AnnDraft =
  | { kind: 'pin'; pin: NormPin }
  | { kind: 'box'; box: NormBox }
  | { kind: 'move'; move: NormMove }
  | null;

export interface ImageBox {
  x: number;
  y: number;
  width: number;
  height: number;
}
