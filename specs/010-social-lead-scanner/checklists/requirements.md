# Feature Specification Checklist: Multi-Channel Social Lead Scanner

## User Interface & Dashboard Requirements
- [ ] Render channel cards for Facebook, Threads, and TikTok
- [ ] Display channel active badge (e.g. "6 đang bật", "3 đang bật")
- [ ] Display lead segment usage badge (e.g. "6 tệp dùng", "3 tệp dùng")
- [ ] Display total lead count formatted with space separators (e.g. `18 420`)
- [ ] Display 7-day trend indicator percentage with green badge (e.g. `+24%`)
- [ ] Display 7-day lead delta subtitle (e.g. `tổng lead · +1 240 trong 7 ngày qua`)
- [ ] Render 24-hour histogram activity chart (`giờ đăng bài (14d)`)
- [ ] Render interactive segment tags/chips with `+N` overflow handling
- [ ] Implement "⚡ Quét ngay" button with loading/spinner & notification feedback
- [ ] Implement "👥 Xem tệp" button navigating to filtered lead list
- [ ] Implement "⚙️ Cấu hình kênh" button opening channel configuration modal
- [ ] Implement "🔲 Mở giao diện kênh" full-screen detail workspace button
- [ ] Display last updated timestamp (`Cập nhật: DD/MM/YYYY HH:mm`)

## Backend & API Pipeline
- [ ] Implement database models (`SocialChannel`, `LeadSegment`, `SocialLead`, `HourlyLeadActivity`, `ScanJob`)
- [ ] Implement abstract scanner base class `BaseSocialScanner`
- [ ] Implement channel adapters (`FacebookScanner`, `ThreadsScanner`, `TikTokScanner`)
- [ ] Implement AI Intent Extractor & Contact Extractor (Phone/Email regex + LLM score)
- [ ] Implement deduplication pipeline (author fingerprint + post hash)
- [ ] Implement async job queue worker for manual and CRON scan runs
- [ ] Create REST API endpoints for overview, scan triggers, segments, hourly chart, and lead querying
