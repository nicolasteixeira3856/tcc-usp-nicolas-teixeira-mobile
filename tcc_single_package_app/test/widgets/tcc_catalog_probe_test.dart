import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tcc_single_package_app/widgets/tcc_catalog_probe.dart';

void main() {
  for (final visibleError in [false, true]) {
    testWidgets(
      visibleError
          ? 'should reject an error in a visible image'
          : 'should wait for a decoded visible image and ignore offscreen images',
      (tester) async {
        final events = <Map<String, Object?>>[];
        final decoded = ValueNotifier(false);
        addTearDown(decoded.dispose);
        await tester.pumpWidget(
          MaterialApp(
            home: Center(
              child: SizedBox(
                width: 200,
                height: 100,
                child: ValueListenableBuilder<bool>(
                  valueListenable: decoded,
                  builder: (context, loaded, child) {
                    return TccCatalogProbe(
                      thumbnails: const {1: 'image-one', 2: 'image-two'},
                      onEvent: (event, fields) =>
                          events.add({'event': event, ...fields}),
                      builder: (context, probe) => ListView(
                        children: [
                          SizedBox(
                            height: 160,
                            child: Align(
                              alignment: Alignment.topLeft,
                              child: Builder(
                                builder: (context) {
                                  if (visibleError) probe.imageError(1);
                                  return probe.imageFrame(1)(
                                    context,
                                    SizedBox(
                                      key: probe.imageKey(1),
                                      width: 72,
                                      height: 72,
                                    ),
                                    loaded ? 0 : null,
                                    false,
                                  );
                                },
                              ),
                            ),
                          ),
                          SizedBox(
                            height: 160,
                            child: Align(
                              alignment: Alignment.topLeft,
                              child: Builder(
                                builder: (context) {
                                  probe.imageError(2);
                                  return SizedBox(
                                    key: probe.imageKey(2),
                                    width: 72,
                                    height: 72,
                                  );
                                },
                              ),
                            ),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
            ),
          ),
        );
        await tester.pump();
        expect(events.where((e) => e['event'] == 'catalog_ready'), isEmpty);
        decoded.value = true;
        await tester.pump();
        await tester.pump();
        await tester.pump();
        if (visibleError) {
          expect(events.where((e) => e['event'] == 'catalog_ready'), isEmpty);
          expect(
            events.where((e) => e['event'] == 'catalog_invalid'),
            hasLength(1),
          );
        } else {
          final ready = events
              .where((e) => e['event'] == 'catalog_ready')
              .single;
          expect(ready['visible_ids'], [1]);
          expect(ready['catalog_ids'], [1, 2]);
          expect(ready['images_decoded'], isTrue);
          expect(events.where((e) => e['event'] == 'catalog_invalid'), isEmpty);
          await tester.drag(find.byType(ListView), const Offset(0, -40));
          await tester.pump();
          expect(
            events.where((e) => e['event'] == 'catalog_invalidated'),
            isNotEmpty,
          );
        }
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
      },
    );
  }
}
