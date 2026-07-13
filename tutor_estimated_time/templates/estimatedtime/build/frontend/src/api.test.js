import { getConfig } from '@edx/frontend-platform';
import { getAuthenticatedHttpClient } from '@edx/frontend-platform/auth';

import {
  syncEstimatedTimeVideoDuration,
  videoDurationUrl,
} from './api';

jest.mock('@edx/frontend-platform', () => ({
  getConfig: jest.fn(),
}));

jest.mock('@edx/frontend-platform/auth', () => ({
  getAuthenticatedHttpClient: jest.fn(),
}));

describe('video duration API helpers', () => {
  let post;
  let infoSpy;
  let warnSpy;
  let errorSpy;

  beforeEach(() => {
    jest.resetAllMocks();
    getConfig.mockReturnValue({ STUDIO_BASE_URL: 'https://studio.example' });
    post = jest.fn();
    getAuthenticatedHttpClient.mockReturnValue({ post });
    infoSpy = jest.spyOn(console, 'info').mockImplementation(() => {});
    warnSpy = jest.spyOn(console, 'warn').mockImplementation(() => {});
    errorSpy = jest.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    infoSpy.mockRestore();
    warnSpy.mockRestore();
    errorSpy.mockRestore();
  });

  it('builds the video duration sync endpoint', () => {
    expect(videoDurationUrl('block-v1:course+run+type@video+block@abc')).toEqual(
      'https://studio.example/estimated-time/api/v1/videos/block-v1%3Acourse%2Brun%2Btype%40video%2Bblock%40abc/duration/',
    );
  });

  it('posts a saved video URL and logs successful duration metadata writes', async () => {
    post.mockResolvedValue({
      data: {
        video_url: 'https://youtu.be/youtube-video',
        source_key: 'https://youtu.be/youtube-video',
        provider: 'youtube',
        duration_seconds: 125,
        lookup_triggered: true,
        metadata_written: true,
      },
    });

    const result = await syncEstimatedTimeVideoDuration('block-v1:video', 'https://youtu.be/youtube-video');

    expect(post).toHaveBeenCalledWith(
      'https://studio.example/estimated-time/api/v1/videos/block-v1%3Avideo/duration/',
    );
    expect(result.duration_seconds).toEqual(125);
    expect(infoSpy).toHaveBeenCalledWith(
      '[Estimated Time] Video source duration lookup succeeded.',
      expect.objectContaining({ sourceKey: 'https://youtu.be/youtube-video', provider: 'youtube' }),
    );
    expect(infoSpy).toHaveBeenCalledWith(
      '[Estimated Time] Parsed video duration value.',
      expect.objectContaining({ durationSeconds: 125 }),
    );
    expect(infoSpy).toHaveBeenCalledWith(
      '[Estimated Time] Video duration metadata written.',
      expect.objectContaining({ durationSeconds: 125 }),
    );
  });

  it('logs cached metadata reuse without triggering an error', async () => {
    post.mockResolvedValue({
      data: {
        video_url: 'https://youtu.be/youtube-video',
        source_key: 'https://youtu.be/youtube-video',
        provider: 'youtube',
        duration_seconds: 125,
        skipped: true,
        cached: true,
        reason: 'cached',
      },
    });

    await syncEstimatedTimeVideoDuration('block-v1:video', 'https://youtu.be/youtube-video');

    expect(infoSpy).toHaveBeenCalledWith(
      '[Estimated Time] Cached video duration metadata reused.',
      expect.objectContaining({ durationSeconds: 125 }),
    );
    expect(errorSpy).not.toHaveBeenCalled();
  });

  it('logs failed API responses and resolves without throwing', async () => {
    post.mockResolvedValue({
      data: {
        video_url: 'https://youtu.be/youtube-video',
        source_key: 'https://youtu.be/youtube-video',
        provider: 'youtube',
        lookup_triggered: true,
        failed: true,
        reason: 'duration-unavailable',
      },
    });

    await expect(
      syncEstimatedTimeVideoDuration('block-v1:video', 'https://youtu.be/youtube-video'),
    ).resolves.toEqual(expect.objectContaining({ failed: true }));
    expect(warnSpy).toHaveBeenCalledWith(
      '[Estimated Time] Video source duration lookup failed or returned no duration.',
      expect.objectContaining({ reason: 'duration-unavailable' }),
    );
  });

  it('logs request failures and returns null', async () => {
    post.mockRejectedValue(new Error('network failed'));

    await expect(syncEstimatedTimeVideoDuration('block-v1:video')).resolves.toBeNull();

    expect(errorSpy).toHaveBeenCalledWith(
      '[Estimated Time] Video duration sync request failed; keeping existing estimate fallback.',
      expect.objectContaining({ blockId: 'block-v1:video' }),
    );
  });
});
