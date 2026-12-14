Loyalty passes support template rendering. If no template is defined, the
default one is used.

## Template definition

A pass template is defined at the class level and it is used to display any object that's
associated with the class. The template defines which fields to display in different
sections of the pass.

The template is divided into the following sections:

### Android

![Overview of pass template layout sections and positions](https://developers.google.com/static/wallet/images/passes/templates/TemplateOverview_android_expressive_passes_NewUX.svg)

### Web

![Overview of pass template layout sections and positions](https://developers.google.com/static/wallet/images/passes/templates/TemplateOverview_OldUX.svg)

### Card title

### Android

|---|---|
| ![Card title layout elements and field positions](https://developers.google.com/static/wallet/images/passes/templates/CardTitle_android_expressive_passes_NewUX.svg) | **Default card title** 1. `class.programLogo` 2. `class.localizedIssuerName` or `class.issuerName` 3. `class.localizedProgramName` or `class.programName` 4. `class.hexBackgroundColor` <br /> **Wide-logo card title** 1. `class.wideProgramLogo` 2. `class.localizedProgramName` or `class.programName` 3. `class.hexBackgroundColor` |

### Web

|---|---|
| ![Card title layout elements and field positions](https://developers.google.com/static/wallet/images/passes/templates/CardTitle_NewUX.svg) | **Default card title** 1. `class.programLogo` 2. `class.localizedIssuerName` or `class.issuerName` 3. `class.localizedProgramName` or `class.programName` 4. `class.hexBackgroundColor` <br /> **Wide-logo card title** 1. `class.wideProgramLogo` 2. `class.localizedProgramName` or `class.programName` 3. `class.hexBackgroundColor` |

The card title section displays the logo, the name of the issuer, and the program title. Neither
the field references used to populate them nor their position can be changed.


When the wide logo field is set, on mobile devices the default template header with the
logo and issuer name is replaced with the wide logo.

Follow the [wide logo image guidelines](https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines.md.txt#wide-logo-image-guidelines) when creating your wide header logo to optimally
display your image on your passes.

### Card template

### Android

![Card template row layout elements and field positions](https://developers.google.com/static/wallet/images/passes/templates/CardTemplateAndroid_android_expressive_passes.svg)

### Web

![Card template row layout elements and field positions](https://developers.google.com/static/wallet/images/passes/templates/CardTemplateWeb.png)


The card template section is used to display extra rows. These rows can
contain text-based structured data fields or text module fields.


You can specify the number of rows that define the number of objects in the
`class.classTemplateInfo.cardTemplateOverride.cardRowTemplateInfos[]`
list. The list requires at least one element and we recommend to use at most
two elements. Each element must be of one of the following types:

- `oneItem`, which accepts one item:
  - `item`
- `twoItems`, which accepts two items:
  - `startItem`
  - `endItem`
- `threeItems`, which accepts three items:
  - `startItem`
  - `middleItem`
  - `endItem`


Each item can be defined as either a single field selector
(`.firstValue`), two field selectors (`.firstValue` and
`.secondValue`), or a predefined item
(`.predefinedItem`). Both the selected field's values and their
respective labels are displayed. When you define two field selectors, the
values of the selected fields are displayed with a "/" separator. The same
goes for the labels of the selected fields. Predefined items are used to
define more complex rendering.


The following code sample shows how to override the card template card row
sections to specify two rows. Each row includes three items that each
reference six class-level `textModuleData` custom fields and their
headers as labels:

### Python

```python
 {
   ... //Rest of class
   "textModulesData": [
        {
            "header": "Label 1",
            "body": "Some info 1",
            "id": "myfield1"
        },
        {
            "header": "Label 2",
            "body": "Some info 2",
            "id": "myfield2"
        },
        {
            "header": "Label 3",
            "body": "Some info 3",
            "id": "myfield3"
        },
        {
            "header": "Label 4",
            "body": "Some info 4",
            "id": "myfield4"
        },
        {
            "header": "Label 5",
            "body": "Some info 5",
            "id": "myfield5"
        },
        {
            "header": "Label 6",
            "body": "Some info 6",
            "id": "myfield6"
        }
    ],
   "classTemplateInfo": {
        "cardTemplateOverride": {
            "cardRowTemplateInfos": [{
                "threeItems": {
                    "startItem": {
                        "firstValue": {
                            "fields": [{
                                "fieldPath": "class.textModulesData['myfield1']"
                            }]
                        }
                    },
                    "middleItem": {
                        "firstValue": {
                            "fields": [{
                                "fieldPath": "class.textModulesData['myfield2']"
                            }]
                        }
                    },
                    "endItem": {
                        "firstValue": {
                            "fields": [{
                                "fieldPath": "class.textModulesData['myfield3']"
                            }]
                        }
                    },
                }
            },{
                "threeItems": {
                    "startItem": {
                        "firstValue": {
                            "fields": [{
                                "fieldPath": "class.textModulesData['myfield4']"
                            }]
                        }
                    },
                    "middleItem": {
                        "firstValue": {
                            "fields": [{
                                "fieldPath": "class.textModulesData['myfield5']"
                            }]
                        }
                    },
                    "endItem": {
                        "firstValue": {
                            "fields": [{
                                "fieldPath": "class.textModulesData['myfield6']"
                            }]
                        }
                    },
                }
            }]
        }
    }
}
    
```

### Java

```java
// Rest of class
  .setTextModulesData((new ArrayList<TextModuleData>() {
    {
      add((new TextModuleData()).setHeader("Label 1")
        .setBody("Some info 1")
        .setId("myfield1"));
      add((new TextModuleData()).setHeader("Label 2")
        .setBody("Some info 1")
        .setId("myfield2"));
      add((new TextModuleData()).setHeader("Label 3")
        .setBody("Some info 3")
        .setId("myfield3"));
      add((new TextModuleData()).setHeader("Label 4")
        .setBody("Some info 4")
        .setId("myfield4"));
      add((new TextModuleData()).setHeader("Label 5")
        .setBody("Some info 5")
        .setId("myfield5"));
      add((new TextModuleData()).setHeader("Label 6")
        .setBody("Some info 5")
        .setId("myfield6"));
    }
  }))
  .setClassTemplateInfo((new ClassTemplateInfo())
    .setCardTemplateOverride((new CardTemplateOverride())
      .setCardRowTemplateInfos(new ArrayList<CardRowTemplateInfo>() {
        {
          add((new CardRowTemplateInfo()).setThreeItems((new CardRowThreeItems())
            .setStartItem((new TemplateItem()).setFirstValue((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
              {
                add((new FieldReference()).setFieldPath("class.textModulesData['myfield1']"));
              }
            })))
            .setMiddleItem((new TemplateItem()).setFirstValue((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
              {
                add((new FieldReference()).setFieldPath("class.textModulesData['myfield2']"));
              }
            })))
            .setEndItem((new TemplateItem()).setFirstValue((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
              {
                add((new FieldReference()).setFieldPath("class.textModulesData['myfield3']"));
              }
            })))
          ));
          add((new CardRowTemplateInfo()).setThreeItems((new CardRowThreeItems())
            .setStartItem((new TemplateItem()).setFirstValue((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
              {
                add((new FieldReference()).setFieldPath("class.textModulesData['myfield4']"));
              }
            })))
            .setMiddleItem((new TemplateItem()).setFirstValue((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
              {
                add((new FieldReference()).setFieldPath("class.textModulesData['myfield5']"));
              }
            })))
            .setEndItem((new TemplateItem()).setFirstValue((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
              {
                add((new FieldReference()).setFieldPath("class.textModulesData['myfield6']"));
              }
            })))
          ));
          }
  })))
    
```

### PHP

```php
// Rest of class
    $textModulesData1 = new Google_Service_Walletobjects_TextModuleData();
    $textModulesData1->setBody("Some info 1");
    $textModulesData1->setHeader("Label 1");
    $textModulesData1->setId("myfield1");

    $textModulesData2 = new Google_Service_Walletobjects_TextModuleData();
    $textModulesData2->setBody("Some info 2");
    $textModulesData2->setHeader("Label 2");
    $textModulesData2->setId("myfield2");

    $textModulesData3 = new Google_Service_Walletobjects_TextModuleData();
    $textModulesData3->setBody("Some info 3");
    $textModulesData3->setHeader("Label 3");
    $textModulesData3->setId("myfield3");

    $textModulesData4 = new Google_Service_Walletobjects_TextModuleData();
    $textModulesData4->setBody("Some info 4");
    $textModulesData4->setHeader("Label 4");
    $textModulesData4->setId("myfield4");

    $textModulesData5 = new Google_Service_Walletobjects_TextModuleData();
    $textModulesData5->setBody("Some info 5");
    $textModulesData5->setHeader("Label 5");
    $textModulesData5->setId("myfield5");

    $textModulesData6 = new Google_Service_Walletobjects_TextModuleData();
    $textModulesData6->setBody("Some info 6");
    $textModulesData6->setHeader("Label 6");
    $textModulesData6->setId("myfield6");

    $textModulesDatas = array($textModulesData1, $textModulesData2, $textModulesData3,
                  $textModulesData4, $textModulesData5, $textModulesData6);

    $startItemField = new Google_Service_Walletobjects_FieldReference();
    $startItemField->setFieldPath("class.textModulesData['myfield1']");

    $startItemFirstValue = new Google_Service_Walletobjects_FieldSelector();
    $startItemFirstValue->setFields(array($startItemField));

    $startItem = new Google_Service_Walletobjects_TemplateItem();
    $startItem->setFirstValue($startItemFirstValue);

    $middleItemField = new Google_Service_Walletobjects_FieldReference();
    $middleItemField->setFieldPath("class.textModulesData['myfield2']");

    $middleItemFirstValue = new Google_Service_Walletobjects_FieldSelector();
    $middleItemFirstValue->setFields(array($middleItemField));

    $middleItem = new Google_Service_Walletobjects_TemplateItem();
    $middleItem->setFirstValue($middleItemFirstValue);

    $endItemField = new Google_Service_Walletobjects_FieldReference();
    $endItemField->setFieldPath("class.textModulesData['myfield3']");

    $endItemFirstValue = new Google_Service_Walletobjects_FieldSelector();
    $endItemFirstValue->setFields(array($endItemField));

    $endItem = new Google_Service_Walletobjects_TemplateItem();
    $endItem->setFirstValue($endItemFirstValue);

    $cardRowTemplate = new Google_Service_Walletobjects_CardRowThreeItems();
    $cardRowTemplate->setStartItem($startItem);
    $cardRowTemplate->setMiddleItem($middleItem);
    $cardRowTemplate->setEndItem($endItem);

    $cardRowTemplateInfo1 = new Google_Service_Walletobjects_CardRowTemplateInfo();
    $cardRowTemplateInfo1->setThreeItems($cardRowTemplate);

    $startItemField2 = new Google_Service_Walletobjects_FieldReference();
    $startItemField2->setFieldPath("class.textModulesData['myfield4']");

    $startItemFirstValue2 = new Google_Service_Walletobjects_FieldSelector();
    $startItemFirstValue2->setFields(array($startItemField2));

    $startItem2 = new Google_Service_Walletobjects_TemplateItem();
    $startItem2->setFirstValue($startItemFirstValue2);

    $middleItemField2 = new Google_Service_Walletobjects_FieldReference();
    $middleItemField2->setFieldPath("class.textModulesData['myfield5']");

    $middleItemFirstValue2 = new Google_Service_Walletobjects_FieldSelector();
    $middleItemFirstValue2->setFields(array($middleItemField2));

    $middleItem2 = new Google_Service_Walletobjects_TemplateItem();
    $middleItem2->setFirstValue($middleItemFirstValue2);

    $endItemField2 = new Google_Service_Walletobjects_FieldReference();
    $endItemField2->setFieldPath("class.textModulesData['myfield6']");

    $endItemFirstValue2 = new Google_Service_Walletobjects_FieldSelector();
    $endItemFirstValue2->setFields(array($endItemField2));

    $endItem2 = new Google_Service_Walletobjects_TemplateItem();
    $endItem2->setFirstValue($endItemFirstValue2);

    $cardRowTemplate2 = new Google_Service_Walletobjects_CardRowThreeItems();
    $cardRowTemplate2->setStartItem($startItem2);
    $cardRowTemplate2->setMiddleItem($middleItem2);
    $cardRowTemplate2->setEndItem($endItem2);

    $cardRowTemplateInfo2 = new Google_Service_Walletobjects_CardRowTemplateInfo();
    $cardRowTemplateInfo2->setThreeItems($cardRowTemplate2);

    $cardTemplateOverride = new Google_Service_Walletobjects_CardTemplateOverride();
    $cardTemplateOverride->setCardRowTemplateInfos(array($cardRowTemplateInfo1,
                  $cardRowTemplateInfo2));

    $classTemplateInfo = new Google_Service_Walletobjects_ClassTemplateInfo();
    $classTemplateInfo->setCardTemplateOverride($cardTemplateOverride);

    $payload->setTextModulesData($textModulesDatas);
    $payload->setClassTemplateInfo($classTemplateInfo);
    
```

The code creates a pass with the following code template section format:
![Example of a label override.](https://developers.google.com/static/wallet/images/passes/templates/LabelOverride.png)


If an item is empty, it isn't displayed. For more details, see
[Field References](https://developers.google.com/wallet/retail/loyalty-cards/resources/template.md.txt#field-references). If all items in a row are
empty, the row isn't displayed. If some but not all items in a row are empty,
the non-empty items are re-arranged and displayed as a row with fewer items.


If you don't override the card template, the default number of rows, the
default number of items, and the default field references are used. For more
details, see [Default template](https://developers.google.com/wallet/retail/loyalty-cards/resources/template.md.txt#default-template).


After you define a
[Hero Image](https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines.md.txt#hero-images), it can appear after the first row, if there are multiple rows in the
`cardRowTemplateInfos` list, or above the row, if there is only
one.

### Card barcode

### Android

|---|---|
| ![Card barcode layout elements and positions](https://developers.google.com/static/wallet/images/passes/templates/CardBarcode_android_expressive_passes_NewUX.svg) | 1. `class.classTemplateInfo` `.cardBarcodeSectionDetails` `.firstTopDetail` 2. `class.classTemplateInfo` `.cardBarcodeSectionDetails` `.secondTopDetail` 3. `object.barcode.type` and `object.barcode.value` or `object.accountId` 4. `object.barcode.alternateText` or `object.accountId` or `object.barcode.value` 5. `class.classTemplateInfo` `.cardBarcodeSectionDetails` `.firstBottomDetail` 6. `object.heroImage` or `class.heroImage` |

### Web

|---|---|
| ![Card barcode layout elements and positions](https://developers.google.com/static/wallet/images/passes/templates/CardBarcode_OldUX.svg) | 1. `class.classTemplateInfo` `.cardBarcodeSectionDetails` `.firstTopDetail` 2. `class.classTemplateInfo` `.cardBarcodeSectionDetails` `.secondTopDetail` 3. `object.barcode.type` and `object.barcode.value` or `object.accountId` 4. `object.barcode.alternateText` or `object.accountId` or `object.barcode.value` 5. `class.classTemplateInfo` `.cardBarcodeSectionDetails` `.firstBottomDetail` |

The card barcode section is used to display extra text or images preceding and following the
barcode. None of the fields in this section are required.

There are three field selectors that can be used to define two side-by-side fields
preceding and one following the barcode. These are displayed with no label and can either be
text-based structured data fields, text module fields, or image module fields. If you
use images, these should follow the [brand guidelines](https://developers.google.com/wallet/retail/loyalty-cards/resources/brand-guidelines.md.txt).

The barcode is defined by a type and a value. For a list of supported barcode types,
see [Reference](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/Barcode#BarcodeType). Furthermore, a text can be
shown right underneath the barcode. This text can make it easier to scan barcodes, among
other uses.

The following code sample shows how to override the barcode section of a pass to display
an image above the barcode:

### Python

```python
#... rest of class
    "imageModulesData": [
        {
            "mainImage": {
                "sourceUri": {
                    "uri":  "http://farm4.staticflickr.com/3738/12440799783_3dc3c20606_b.jpg",
                    "description": "Coffee"
                }
            },
            "id": "myimage"
        }
    ],
    "classTemplateInfo": {
        "cardBarcodeSectionDetails": {
            "firstTopDetail": {
                "fieldSelector": {
                    "fields": [
                        {
                        "fieldPath": "class.imageModulesData['myimage'].mainImage"
                        }
                    ]
                }
            }
        }
    }
}
    
```

### Java

```java
//... rest of class
  .setImageModulesData((new ArrayList<ImageModuleData>() {
    {
      add((new ImageModuleData())
        .setId("myimage")
        .setMainImage((new Image()).setSourceUri((new ImageUri()).setDescription("Coffee beans")
          .setUri("http://farm4.staticflickr.com/3738/12440799783_3dc3c20606_b.jpg"))));
        }
      }))
      .setClassTemplateInfo((new ClassTemplateInfo())
        .setCardBarcodeSectionDetails((new CardBarcodeSectionDetails())
          .setFirstTopDetail((new BarcodeSectionDetail())
            .setFieldSelector((new FieldSelector())
              .setFields((new ArrayList<FieldReference>(){
                {
                  add((new FieldReference()).setFieldPath("class.imageModulesData['myimage'].mainImage"));
                }
            })))))
      }
    
```

### PHP

```php
//... rest of class
    $imageUri = new Google_Service_Walletobjects_ImageUri();
    $imageUri->setUri("https://farm8.staticflickr.com/7340/11177041185_a61a7f2139_o.jpg");
    $imageUri->setDescription("Baconrista flights image");
    $image = new Google_Service_Walletobjects_Image();
    $image->setSourceUri($imageUri);
    $imageModulesData = new Google_Service_Walletobjects_ImageModuleData();
    $imageModulesData->setMainImage($image);
            $imageModulesData->setId("myimage");

    $cardBarcodeFieldReference = new Google_Service_Walletobjects_FieldReference();
    $cardBarcodeFieldReference->setFieldPath("class.imageModulesData['myimage'].mainImage");

    $cardBarcodeFieldSelector = new Google_Service_Walletobjects_FieldSelector();
    $cardBarcodeFieldSelector->setFields(array($cardBarcodeFieldReference));

    $cardBarcodeDetail = new Google_Service_Walletobjects_BarcodeSectionDetail();
    $cardBarcodeDetail->setFieldSelector($cardBarcodeFieldSelector);

    $cardBarcodeSectionDetails = new Google_Service_Walletobjects_CardBarcodeSectionDetails();
    $cardBarcodeSectionDetails->setFirstTopDetail($cardBarcodeDetail);

    $classTemplateInfo = new Google_Service_Walletobjects_ClassTemplateInfo();
    $classTemplateInfo->setCardBarcodeSectionDetails($cardBarcodeSectionDetails);

    $payload->setClassTemplateInfo($classTemplateInfo);
            $payload->setImageModuleData($imageModulesData);
    
```

The code creates a pass with the following barcode section format:
![Example of a card barcode override.](https://developers.google.com/static/wallet/images/passes/templates/BarcodeOverride.png)

If you don't override the barcode section, the default barcode fields are used.
For more information, see [Default template](https://developers.google.com/wallet/retail/loyalty-cards/resources/template.md.txt#default-template).

### Bottom section

### Android

|---|---|
| ![Details template bottom sections and items](https://developers.google.com/static/wallet/images/passes/templates/DetailsTemplate_android_expressive_passes_NewUX.svg) | - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[0].item` - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[1].item` - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[2].item` - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[3].item` - ... |

### Web

|---|---|
| ![Details template bottom sections and items](https://developers.google.com/static/wallet/images/passes/templates/DetailsTemplate_OldUX.svg) | - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[0].item` - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[1].item` - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[2].item` - `class.classTemplateInfo.detailsTemplateOverride` `.detailsItemInfos[3].item` - ... |

The bottom section is a list of items
`class.classTemplateInfo.detailsTemplateOverride.detailsItemInfos[]`. The items can
contain any kind of structured data fields, text module fields, link module fields, image module
fields, or messages.

Each item can be defined as either a single field selector (`.firstValue`),
two field selectors (`.firstValue` and `.secondValue`), or a
predefined item (`.predefinedItem`). Both the selected field's values and their
respective labels are displayed. When you define two field selectors, the values of the
selected fields are displayed with a "/" separator. The same goes for the labels of the
selected fields. Predefined items are used to define more complex rendering. Image module fields
are rendered at full-width without a label.

The following code sample shows how to override the bottom section of the pass to show a single
`linksModuleData` field with its label:

### Python

```python
//... rest of class
   "linksModuleData": {
        "uris": [
            {
                "uri": "http://maps.google.com/",
                "description": "Nearby Locations",
                "id":"mylink"
            }
        ]
    },
   "classTemplateInfo": {
        "detailsTemplateOverride": {
            "detailsItemInfos": [
                {
                    "item":{
                        "firstValue": {
                            "fields": [{
                                "fieldPath": "class.linksModuleData.uris['mylink']"
                            }]
                        }
                    }
                }
            ]
        }
     }
//... rest of class
    
```

### Java

```java
 //... rest of class
  .setLinksModuleData((new ArrayList<LinksModuleData>() {
    {
      add((new LinksModuleData()).setDescription("Nearby Locations")
        .setUri("http://maps.google.com/")
        .setId("mylink"));
      }))
      .setClassTemplateInfo((new ClassTemplateInfo())
        .setDetailsTemplateOverride((new DetailsTemplateOverride())
          .setDetailsItemInfos(new ArrayList<DetailsItemInfo>(){
            {
              add((new DetailsItemInfo())
                .setItem((new TemplateItem()).setFirstValue((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
                  {
                    add((new FieldReference()).setFieldPath("class.linksModuleData.uris['mylink']"));
                  }
                }))));
              }
            }))
//... rest of class
    
```

### PHP

```php
    //... rest of class building
    $locationUri = new Google_Service_Walletobjects_Uri();
    $locationUri->setUri("http://maps.google.com/");
    $locationUri->setDescription("Nearby Locations");
    $locationUri->setId("mylink");

    $linksModuleData = new Google_Service_Walletobjects_LinksModuleData();
    $linksModuleData->setUris(array($locationUri));

    $detailItemFieldReference = new Google_Service_Walletobjects_FieldReference();
    $detailItemFieldReference->setFieldPath("class.linksModuleData.uris['mylink']");
    $detailItemFieldSelector = new Google_Service_Walletobjects_FieldSelector();
    $detailItemFieldSelector->setFields(array($detailItemFieldReference));

    $detailItem = new Google_Service_Walletobjects_TemplateItem();
    $detailItem->setFirstValue($detailItemFieldSelector);

    $detailsItemInfo = new Google_Service_Walletobjects_DetailsItemInfo();
    $detailsItemInfo->setItem($detailItem);

    $cardDetailsTemplateOverride = new Google_Service_Walletobjects_DetailsTemplateOverride();
    $cardDetailsTemplateOverride->setDetailsItemInfos(array($detailsItemInfo));

    $classTemplateInfo = new Google_Service_Walletobjects_ClassTemplateInfo();
    $classTemplateInfo->setDetailsTemplateOverride($cardDetailsTemplateOverride);

    $payload->setClassTemplateInfo($classTemplateInfo);
    $payload->setLinksModuleData($linksModuleData);
    //... rest of class
    
```

The code creates a pass with the following bottom section format:
![Example of a bottom section
override.](https://developers.google.com/static/wallet/images/passes/templates/DetailOverride.png)

If an item is empty, it isn't displayed. For more details, see
[Field References](https://developers.google.com/wallet/retail/loyalty-cards/resources/template.md.txt#field-references).

If you don't override the bottom section, the default list of reference fields in the
default order is displayed. For more information,
see [Default template](https://developers.google.com/wallet/retail/loyalty-cards/resources/template.md.txt#default-template).

### List template

|---|---|
| ![List template elements](https://developers.google.com/static/wallet/images/passes/templates/ListTemplate.svg) | 1. `class.classTemplateInfo.listTemplateOverride` `.firstRowOption.fieldOption.fields[]` 2. `class.classTemplateInfo.listTemplateOverride` `.secondRowOption.fields[]` 3. `class.programLogo` 4. `class.hexBackgroundColor` |

The list template section is used to select what field to display in the "Passes" view of
the Google Wallet app. The pass is represented in the list with the logo, background color, and
three rows.

The following code sample shows how to override the list template of a pass to show a
single passes' object expiration date field in the first row of the list template:

### Python

```python
#... rest of class definition
   "classTemplateInfo": {
        "listTemplateOverride":{
            "firstRowOption": {
                "fieldOption":{
                    "fields": [{
                        "fieldPath": "object.validTimeInterval.end"
                    }]
                }
            }
        }
   }
}
    
```

### Java

```java
//... rest of class
  .setClassTemplateInfo((new ClassTemplateInfo())
    .setListTemplateOverride((new ListTemplateOverride())
      .setFirstRowOption((new FirstRowOption())
        .setFieldOption((new FieldSelector()).setFields(new ArrayList<FieldReference>(){
          {
            add((new FieldReference()).setFieldPath("object.validTimeInterval.end"));
          }
        }))))
//... rest of class
    
```

### PHP

```php
    //... rest of class
    $fieldReference = new Google_Service_Walletobjects_FieldReference();
    $fieldReference->setFieldPath("object.validTimeInterval.end");

    $fieldOption = new Google_Service_Walletobjects_FieldSelector();
    $fieldOption->setFields(array($fieldReference));

    $firstRowOption = new Google_Service_Walletobjects_FirstRowOption();
    $firstRowOption->setFieldOption($fieldOption);

    $listTemplateOverride = new Google_Service_Walletobjects_ListTemplateOverride();
    $listTemplateOverride->setFirstRowOption($firstRowOption);

    $classTemplateInfo = new Google_Service_Walletobjects_ClassTemplateInfo();
    $classTemplateInfo->setListTemplateOverride($listTemplateOverride);

    $payload->setClassTemplateInfo($classTemplateInfo);
    //... rest of class
    
```

The code creates a pass with the following list template rendition:
![Example of a list
override.](https://developers.google.com/static/wallet/images/passes/templates/ListOverride.png)


The three rows can be defined with a field selector.

The fields are displayed with no label.

### Labels

All structured data fields have a label provided by Google. Google is responsible for
providing a translation for each of these labels in all the supported languages.

You can customize some of these labels using one of
the `class.custom<name_of_the_field>Label` fields. When you customize a label,
you become responsible for providing translations for that specific label in all the languages
that you wish to support.

### Field references

Field references are used in different parts of the template with the
form `class.classTemplateInfo.*.fields[]`. A field reference contains a list
of paths to structured data fields, text module fields, link module fields, image module
fields, or messages.

Not all types of paths are allowed in every field reference. For example, some field
references only allow paths to text-based structured data fields or text module fields.
Text-based structured fields are structured data fields of type string, localized string,
date, or money.

The list can be used to implement a fallback logic. This means that if the first path in
the list resolves to an empty field, the next path is evaluated. The fallback logic is
mainly targeted at text-based structured data fields or text module fields. Do not mix
different types of fields in the same list. Use the fallback logic with caution and only
in specific situations when you expect a consistent pattern of fields that exist in some
objects but not others. Most of the time, it's easier to create separate classes for
separate use cases.

If all paths in a field reference list resolve to empty fields, the item that uses the
field reference isn't displayed. If you want the item that uses the field reference to
always be present, make sure that at least one path isn't empty. We recommend that you
set a field to a special character, such as '-', to represent a null value, even if some
fields allow strings with just a space.

In order to reference a field contained in a list, you can use the index of the field in
the list or, in most cases, you can use a reference ID. Items of a list that can be referenced
by ID have a `.id` field. We recommend that you use a reference ID over the index
of the field in the list when available.

Here is an example of how to reference fields contained in a list.

- `object.imageModulesData[0].id = my-first-id`
- `object.imageModulesData[1].id = my-second-id`
- `class.detailsTemplateOverride.detailsItemInfos[0].item.firstValue.fields[0].fieldPath = object.imageModulesData['my-second-id']`
- `class.detailsTemplateOverride.detailsItemInfos[1].item.firstValue.fields[0].fieldPath = object.imageModulesData[0]`

In this case, the first item in the details section of the pass is the second image declared
in the object. While, the second item in the details section of the pass is the first image
declared in the object.

## Default template

### Android

|---|---|
| ![Default pass template layout elements and positions](https://developers.google.com/static/wallet/images/passes/templates/DefaultTemplate_loyalty_android_expressive_passes_Android.svg) | 1. `class.programLogo` 2. `class.localizedIssuerName` or `class.issuerName` 3. `class.localizedProgramName` or `class.programName` 4. `object.barcode.type` and `object.barcode.value` or `object.accountId` 5. `object.barcode.alternateText` or `object.accountId` or `object.barcode.value` 6. POINTS or `object.loyaltyPoints.localizedLabel` or `object.loyaltyPoints.label` 7. `object.loyaltyPoints.balance` 8. REWARDS or `object.secondaryLoyaltyPoints.localizedLabel` or `object.secondaryLoyaltyPoints.label` 9. `object.secondaryLoyaltyPoints.balance` 10. `class.hexBackgroundColor` 11. `object.heroImage` or `class.heroImage` 12. MEMBER NAME or `class.localizedAccountNameLabel` or `class.accountNameLabel` 13. `object.accountName` 14. MEMBER ID or `class.localizedAccountIdLabel` or `class.accountIdLabel` 15. `object.accountId` 16. REWARDS TIER or `class.localizedRewardsTierLabel` or `class.rewardsTierLabel` 17. `class.localizedRewardsTier` or `class.rewardsTier` 18. SECONDARY REWARDS TIER or `class.localizedSecondaryRewardsTierLabel` or `class.secondaryRewardsTierLabel` 19. `class.localizedSecondaryRewardsTier` or `class.secondaryRewardsTier` 20. `class.messages[\].header` 21. *`class.messages[`* `].body` 22. `object.messages[\].header` 23. *`object.messages[`* `].body` 24. `class.textModulesData[0..9].header` 25. `class.textModulesData[0..9].body` 26. `object.textModulesData[0..9].header` 27. `object.textModulesData[0..9].body` 28. `class.linksModuleData.uris[\].description` 29. *`object.linksModuleData.uris[`* `].description` 30. `class.homepageUri` |

### Web

|---|---|
| ![Default pass template layout elements and positions](https://developers.google.com/static/wallet/images/passes/templates/DefaultTemplate_Loyalty_Web.svg) | 1. `class.programLogo` 2. `class.localizedIssuerName` or `class.issuerName` 3. `class.localizedProgramName` or `class.programName` 4. `object.barcode.type` and `object.barcode.value` or `object.accountId` 5. `object.barcode.alternateText` or `object.accountId` or `object.barcode.value` 6. POINTS or `object.loyaltyPoints.localizedLabel` or `object.loyaltyPoints.label` 7. `object.loyaltyPoints.balance` 8. REWARDS or `object.secondaryLoyaltyPoints.localizedLabel` or `object.secondaryLoyaltyPoints.label` 9. `object.secondaryLoyaltyPoints.balance` 10. `class.hexBackgroundColor` 11. `object.heroImage` or `class.heroImage` 12. MEMBER NAME or `class.localizedAccountNameLabel` or `class.accountNameLabel` 13. `object.accountName` 14. MEMBER ID or `class.localizedAccountIdLabel` or `class.accountIdLabel` 15. `object.accountId` 16. REWARDS TIER or `class.localizedRewardsTierLabel` or `class.rewardsTierLabel` 17. `class.localizedRewardsTier` or `class.rewardsTier` 18. SECONDARY REWARDS TIER or `class.localizedSecondaryRewardsTierLabel` or `class.secondaryRewardsTierLabel` 19. `class.localizedSecondaryRewardsTier` or `class.secondaryRewardsTier` 20. `class.messages[\].header` 21. *`class.messages[`* `].body` 22. `object.messages[\].header` 23. *`object.messages[`* `].body` 24. `class.textModulesData[0..9].header` 25. `class.textModulesData[0..9].body` 26. `object.textModulesData[0..9].header` 27. `object.textModulesData[0..9].body` 28. `class.linksModuleData.uris[\].description` 29. *`object.linksModuleData.uris[`* `].description` 30. `class.homepageUri` |

> [!NOTE]
> **Note:** This image includes all fields necessary to complete the default loyalty pass template. However, not all of these fields are required to create a valid `LoyaltyClass` or `LoyaltyObject`. Refer to the `LoyaltyClass` `insert` and the `LoyaltyObject` `insert` methods for a list of required fields.

For image module fields, we show one and only one image module field from the class and one and
only one image module field from the object. If you need more than one image module field at
either level, override the default template.

For text module fields, we only show a maximum of 20 text module fields from the class and 20
text module fields from the object. The fields are displayed in the same order in which they are
defined in the array. If you need more than 20 text module fields at either level, override the
default template.

For messages, we only show a maximum of 20 messages from the class and 20 messages from the
the object. We don't guarantee the order of the messages. If you need more than 20 messages at
either level, or a guarantee for any orders, override the default template.

For the links module field, there is no limit on the number of uris you can define. Uris are
diplayed grouped in the following order for each level (class or object):

1. Map coordinates
2. Telephone numbers
3. Email addresses
4. Web pages

For each group, URIs are displayed in the same order in which they are defined in the array.
If you need a different ordering, override the default template.

## Partner Triggered Notifications

### Add Message and Notify

#### Background

After a user adds a pass you may want to send them a message related to the
pass and ensure they are notified about it. Using the [Add Message API](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyclass/addmessage)
request with a `message_type` equal to
**`TEXT_AND_NOTIFY`** the following occurs:

1. A "[Message](https://developers.google.com/wallet/reference/rest/v1/Message.md.txt)" item is added to the "back of pass" (aka [Details
   Template](https://developers.google.com/wallet/retail/loyalty-cards/resources/template#details-template)) and a push notification is sent to users with the pass saved.
2. Once the user taps the notification it opens Google Wallet to the front of the pass (a.k.a. Card view) and the user will see a callout at the top of the screen with a "View Message" button.
3. Clicking the callout will take users to the back of the pass, where new unread messages are highlighted.

#### Some considerations when sending messages with notifications to users

- Users must have notifications enabled for their passes to receive the push notifications related to messages.
- Messages may contain URIs to your website or app. Hyperlinks must be a website or app related to the pass. It is a violation of the [Acceptable Use Policy](https://payments.developers.google.com/terms/aup) to send users to links not related to the pass.
- You may send a maximum of 3 messages that trigger a push notification in a 24 hour period. Google may throttle your push notification delivery quota if it deems you are spamming your users.
- The push notification users see on their lock screen is controlled by Google Wallet.
- You can use the [UPDATE](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyclass/update) or [PATCH](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyclass/patch) methods to edit or remove message data using the regular class or object endpoint.

#### Integration Steps

When you want to notify users about a new issuer message added using the
AddMessage API, you will need to update the [AddMessageRequest](https://developers.google.com/wallet/reference/rest/v1/AddMessageRequest.md.txt)
so that the [Message](https://developers.google.com/wallet/reference/rest/v1/Message.md.txt)
which contains your new text has the [MessageType](https://developers.google.com/wallet/reference/rest/v1/Message.md.txt#MessageType)
**TEXT_AND_NOTIFY** instead of **TEXT**.

#### Example JSON Request to add message and notify in a Passes Class

```
  ...
  "id": ISSUER_ID.CLASS_ID",
  "message":
    {
        "header":"My Class message header",
        "body": "My Class message body with a <a href="https://wallet.google">Hyperlink<\a>",
        "id": "message_id",
        "message_type": "TEXT_AND_NOTIFY"
    },
  ...
```

#### Example JSON Request to add message and notify in a Passes Object

```
  ...
  "id": OBJECT_ID",
  "classId": "ISSUER_ID.CLASS_ID",
  "message":
    {
        "header":"My Object message header",
        "body": "My Object message body with a <a href="http://play.google.com/store/apps/details?id=com.google.android.apps.maps">Hyperlink<\a>",
        "id": "message_id",
        "message_type": "TEXT_AND_NOTIFY"
    },
  ...
```

#### Example [Response](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyclass/addmessage#response-body) to add message and notify for a Pass Class

```
  // The updated resource
  …
    {
      "kind": "walletobjects#walletObjectMessage",
      "header": "My Object message header",
      "body": "My Object message body with a <a href="http://play.google.com/store/apps/details?id=com.google.android.apps.maps">Hyperlink<\a>",
      "id": "message_id",
      "messageType": "textAndNotify"
    },
  …
```

#### Exception handling

Any attempts to notify more than 3 times will yield a
**QuotaExceededException** response. Any further updates to the
pass can be set using "**TEXT** " instead of
"**TEXT_AND_NOTIFY** " as discussed in the [Integration
Steps](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/trigger-push-notifications#add-message-and-notify-integration-steps).

### Update Field and Notify

#### Background

After a user adds a pass you may want to trigger a push notification when you update certain
fields. The notification will appear on the user's lock screen and inform them that there is
an update on their pass. This notification will only trigger for a specific subset of fields
defined [below](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/trigger-push-notifications.md.txt#update-field-and-notify-supported-fields) using the UPDATE and PATCH
API methods. Once an API call to update the pass is made the following occurs:

1. A push notification is triggered and displayed on the user's lock screen, informing them of a pass update.
2. Once the user taps the notification it opens Google Wallet to the front of the pass (a.k.a. Card view) and the user will see a callout at the top of the screen with a "Review update" button.
3. Clicking the button brings the user to a screen where they can see the fields that were changed by the update.

#### Some considerations when sending field update notifications

- Users must have notifications enabled for their passes to receive the push notifications related to updates.
- A notification is only triggered if the start time of the event or flight is in 3 hours or less to avoid spamming users.
- You may send a maximum of 3 updates that trigger a push notification in a 24 hour period. Google may throttle your push notification delivery quota if it deems you are spamming your users.
- The push notification that users see on their lock screen is controlled by Google Wallet.
- The `notifyPreference` field is a transient field that only lives on this request. For future requests when you wish to trigger a notification, you will have to reset this field on the class or object request.

#### Integration Steps

In order to trigger these notifications, you will need to use the [existing UPDATE or PATCH
calls](https://developers.google.com/wallet/retail/loyalty-cards/use-cases/updates#use_the_google_wallet_api) and specify the notifyPreference. When updating a field on a class or object, you can
add a new field, `notifyPreference`, to the class or object request to trigger the
notification.

#### Example JSON Request to update and notify in a Class

```
    …
    "dateTime":
        {
            "kind": "walletobjects#eventDateTime",
            "doorsOpen": "2024-09-23T19:20:50.00"
        },
    "multipleDevicesAndHoldersAllowedStatus": "multipleHolders",
    "notifyPreference": "notifyOnUpdate",
    …
  
```

Setting the `notifyPreference` to `notifyOnUpdate` will trigger a notification, provided the updated field is currently supported.

#### Supported fields

##### [LoyaltyClass](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyclass#resource:-loyaltyclass)

- rewardsTier
- secondaryRewardsTier
- programName

##### [LoyaltyObject](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyobject)

- loyaltyPoints.balance
- secondaryLoyaltyPoints.balance

### Nearby Notifications

This feature will show users who have enabled notifications and granted precise, always on location access to the Google Wallet app a push notification reminding them that they have saved a pass relevant to their current location.  

#### Integration Steps

#### How to use

To use this feature, you need to add locations to your classes and objects. You can add up to 10
locations per class and 10 per object. Use `MerchantLocations` in your class or object
definition. You can add these locations when you use the `insert`, `patch`,
or `update` methods.

After you add locations to a class or object, Google will send notifications to users when they
are nearby. Google decides how close a user needs to be and how long they need to stay in the area
before the notification is sent. Google also controls the text of the notification.
An example of a LoyaltyClass with the MerchantLocations set:

```
{
  "kind": "walletobjects#loyaltyClass",
  "programLogo": {
  "kind": "walletobjects#image",
  "sourceUri": {
    "uri":
    ...
  }
  },
  "localizedProgramName": {
    "kind": "walletobjects#localizedString",
    "defaultValue": {
      "kind": "walletobjects#translatedString",
      "language": "en",
      "value": "Program Name",
    }
  },
  "id": Id1234,
  "version": "1",
  "allowMultipleUsersPerObject": true,
  "reviewStatus": "underReview",
  "enableSmartTap": false,
  "localizedIssuerName": {
    "kind": "walletobjects#localizedString",
    "defaultValue": {
      "kind": "walletobjects#translatedString",
      "language": "en",
      "value": "Issuer Name"
    }
  },
  "multipleDevicesAndHoldersAllowedStatus": "multipleHolders",
  "merchantLocations": [
    {
      "latitude": 37.79020867928078,
      "longitude": -122.39004
    },
    {
      "latitude": 37.42587,
      "longitude": -122.08620
    },
  ]
}
```

#### Expected Behavior

Users should get a sticky notifications about their passes when they are at one of the specified MerchantLocations.
If they click the notification, it will open their pass in Google Wallet.
Users can dismiss the notification with the swipe gesture. When a user leaves the location, the notification will disappear.

Keeping passes updated is an important way to engage with your customers and
build a positive experience.

There are two resources that can be updated: The `LoyaltyClass` and the
`LoyaltyObject`.

## Best Practices

The following list contains helpful information to consider when updating your
loyalty card classes and objects:

- When you want to update an entire class or object, send an `update` request. When you want to update a small number of fields in a class or object, send a `patch` request.
- When you make an `update` request, the entire object or class is updated. This means that any fields not included in the request will be cleared. Before sending an `update` request, we recommend you send a `GET` request to ensure you are working with the latest version and all of the intended fields are included in your request.
- When making a `patch` request, only the patched fields are updated. Before sending a `patch` request, consider optionally sending a `GET` request to compare your changes against the latest version.
- When making `patch` requests to update arrays, the original array is replaced with the one included in the request body. You cannot modify the elements in an array individually.
- In some cases, you may not know when changes happen, or when to trigger updates. Consider periodically scheduling `update` or `patch` requests for all classes and objects.

## Update a Passes Class

### Use the Google Wallet Business Console

Pass classes (not objects) can be modified directly in the
[Google Pay \& Wallet Console](https://goo.gle/wallet-console).

1. Navigate to the console
2. Select **Google Wallet API**
3. Select the class you want to modify
4. Select **Edit**
5. Update the class properties
6. Select **Save**

Once you save your changes, the class is updated automatically for any
loyalty holders.

### Use the Google Wallet API

Updating the `LoyaltyClass` affects all users who have been provisioned
loyalty cards using this class. For example, to update the logo for
your loyalty cards, you would submit an `update` or `patch` request to
the Google Wallet API at either of the following endpoints. The `resourceId`
value would be the class ID (`ISSUER_ID.CLASS_SUFFIX`).

    # Update
    PUT https://walletobjects.googleapis.com/walletobjects/v1/loyaltyclass/{resourceId}

    # Patch
    PATCH https://walletobjects.googleapis.com/walletobjects/v1/loyaltyclass/{resourceId}

> [!NOTE]
> **Note:** The `PATCH` method supports patch semantics.

For more information, see the
[API reference](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyclass).

### Java


To start your integration in Java, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/java).

```java
/**
 * Update a class.
 *
 * <p><strong>Warning:</strong> This replaces all existing class attributes!
 *
 * @param issuerId The issuer ID being used for this request.
 * @param classSuffix Developer-defined unique ID for this pass class.
 * @return The pass class ID: "{issuerId}.{classSuffix}"
 */
public String updateClass(String issuerId, String classSuffix) throws IOException {
  LoyaltyClass updatedClass;

  // Check if the class exists
  try {
    updatedClass =
        service.loyaltyclass().get(String.format("%s.%s", issuerId, classSuffix)).execute();
  } catch (GoogleJsonResponseException ex) {
    if (ex.getStatusCode() == 404) {
      // Class does not exist
      System.out.printf("Class %s.%s not found!%n", issuerId, classSuffix);
      return String.format("%s.%s", issuerId, classSuffix);
    } else {
      // Something else went wrong...
      ex.printStackTrace();
      return String.format("%s.%s", issuerId, classSuffix);
    }
  }

  // Class exists
  // Update the class by adding a homepage
  updatedClass.setHomepageUri(
      new Uri()
          .setUri("https://developers.google.com/wallet")
          .setDescription("Homepage description"));

  // Note: reviewStatus must be 'UNDER_REVIEW' or 'DRAFT' for updates
  updatedClass.setReviewStatus("UNDER_REVIEW");

  LoyaltyClass response =
      service
          .loyaltyclass()
          .update(String.format("%s.%s", issuerId, classSuffix), updatedClass)
          .execute();

  System.out.println("Class update response");
  System.out.println(response.toPrettyString());

  return response.getId();
}
```

### PHP


To start your integration in PHP, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/php).

```php
/**
 * Update a class.
 *
 * **Warning:** This replaces all existing class attributes!
 *
 * @param string $issuerId The issuer ID being used for this request.
 * @param string $classSuffix Developer-defined unique ID for this pass class.
 *
 * @return string The pass class ID: "{$issuerId}.{$classSuffix}"
 */
public function updateClass(string $issuerId, string $classSuffix)
{
  // Check if the class exists
  try {
    $updatedClass = $this->service->loyaltyclass->get("{$issuerId}.{$classSuffix}");
  } catch (Google\Service\Exception $ex) {
    if (!empty($ex->getErrors()) && $ex->getErrors()[0]['reason'] == 'classNotFound'
    ) {
      // Class does not exist
      print("Class {$issuerId}.{$classSuffix} not found!");
      return "{$issuerId}.{$classSuffix}";
    } else {
      // Something else went wrong...
      print_r($ex);
      return "{$issuerId}.{$classSuffix}";
    }
  }

  // Update the class by adding a homepage
  $updatedClass->setHomepageUri(new Uri([
      'uri' => 'https://developers.google.com/wallet',
      'description' => 'Homepage description'
    ]));

  // Note: reviewStatus must be 'UNDER_REVIEW' or 'DRAFT' for updates
  $updatedClass->setReviewStatus('UNDER_REVIEW');

  $response = $this->service->loyaltyclass->update("{$issuerId}.{$classSuffix}", $updatedClass);

  print "Class update response\n";
  print_r($response);

  return $response->id;
}
```

### Python


To start your integration in Python, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/python).

```python
def update_class(self, issuer_id: str, class_suffix: str) -> str:
    """Update a class.

    **Warning:** This replaces all existing class attributes!

    Args:
        issuer_id (str): The issuer ID being used for this request.
        class_suffix (str): Developer-defined unique ID for this pass class.

    Returns:
        The pass class ID: f"{issuer_id}.{class_suffix}"
    """

    # Check if the class exists
    try:
        response = self.client.loyaltyclass().get(resourceId=f'{issuer_id}.{class_suffix}').execute()
    except HttpError as e:
        if e.status_code == 404:
            print(f'Class {issuer_id}.{class_suffix} not found!')
            return f'{issuer_id}.{class_suffix}'
        else:
            # Something else went wrong...
            print(e.error_details)
            return f'{issuer_id}.{class_suffix}'

    # Class exists
    updated_class = response

    # Update the class by adding a homepage
    updated_class['homepageUri'] = {
        'uri': 'https://developers.google.com/wallet',
        'description': 'Homepage description'
    }

    # Note: reviewStatus must be 'UNDER_REVIEW' or 'DRAFT' for updates
    updated_class['reviewStatus'] = 'UNDER_REVIEW'

    response = self.client.loyaltyclass().update(
        resourceId=f'{issuer_id}.{class_suffix}',
        body=updated_class).execute()

    print('Class update response')
    print(response)

    return f'{issuer_id}.{class_suffix}'
```

### C#


To start your integration in C#, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/dotnet).

```c#
/// <summary>
/// Update a class.
/// <para />
/// <strong>Warning:</strong> This replaces all existing class attributes!
/// </summary>
/// <param name="issuerId">The issuer ID being used for this request.</param>
/// <param name="classSuffix">Developer-defined unique ID for this pass class.</param>
/// <returns>The pass class ID: "{issuerId}.{classSuffix}"</returns>
public string UpdateClass(string issuerId, string classSuffix)
{
  // Check if the class exists
  Stream responseStream = service.Loyaltyclass
      .Get($"{issuerId}.{classSuffix}")
      .ExecuteAsStream();

  StreamReader responseReader = new StreamReader(responseStream);
  JObject jsonResponse = JObject.Parse(responseReader.ReadToEnd());

  if (jsonResponse.ContainsKey("error"))
  {
    if (jsonResponse["error"].Value<int>("code") == 404)
    {
      // Class does not exist
      Console.WriteLine($"Class {issuerId}.{classSuffix} not found!");
      return $"{issuerId}.{classSuffix}";
    }
    else
    {
      // Something else went wrong...
      Console.WriteLine(jsonResponse.ToString());
      return $"{issuerId}.{classSuffix}";
    }
  }

  // Class exists
  LoyaltyClass updatedClass = JsonConvert.DeserializeObject<LoyaltyClass>(jsonResponse.ToString());

  // Update the class by adding a homepage
  updatedClass.HomepageUri = new Google.Apis.Walletobjects.v1.Data.Uri
  {
    UriValue = "https://developers.google.com/wallet",
    Description = "Homepage description"
  };

  // Note: reviewStatus must be 'UNDER_REVIEW' or 'DRAFT' for updates
  updatedClass.ReviewStatus = "UNDER_REVIEW";

  responseStream = service.Loyaltyclass
      .Update(updatedClass, $"{issuerId}.{classSuffix}")
      .ExecuteAsStream();

  responseReader = new StreamReader(responseStream);
  jsonResponse = JObject.Parse(responseReader.ReadToEnd());

  Console.WriteLine("Class update response");
  Console.WriteLine(jsonResponse.ToString());

  return $"{issuerId}.{classSuffix}";
}
```

### Node.js


To start your integration in Node, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/nodejs).

```javascript
/**
 * Update a class.
 *
 * **Warning:** This replaces all existing class attributes!
 *
 * @param {string} issuerId The issuer ID being used for this request.
 * @param {string} classSuffix Developer-defined unique ID for this pass class.
 *
 * @returns {string} The pass class ID: `${issuerId}.${classSuffix}`
 */
async updateClass(issuerId, classSuffix) {
  let response;

  // Check if the class exists
  try {
    response = await this.client.loyaltyclass.get({
      resourceId: `${issuerId}.${classSuffix}`
    });
  } catch (err) {
    if (err.response && err.response.status === 404) {
      console.log(`Class ${issuerId}.${classSuffix} not found!`);
      return `${issuerId}.${classSuffix}`;
    } else {
      // Something else went wrong...
      console.log(err);
      return `${issuerId}.${classSuffix}`;
    }
  }

  // Class exists
  let updatedClass = response.data;

  // Update the class by adding a homepage
  updatedClass['homepageUri'] = {
    'uri': 'https://developers.google.com/wallet',
    'description': 'Homepage description'
  };

  // Note: reviewStatus must be 'UNDER_REVIEW' or 'DRAFT' for updates
  updatedClass['reviewStatus'] = 'UNDER_REVIEW';

  response = await this.client.loyaltyclass.update({
    resourceId: `${issuerId}.${classSuffix}`,
    requestBody: updatedClass
  });

  console.log('Class update response');
  console.log(response);

  return `${issuerId}.${classSuffix}`;
}
```

## Update a Passes Object

Updating an individual `LoyaltyObject` affects only the user who has been
provisioned that specific object. You should regularly update individual
loyalty cards to reflect changes that affect your customers and keep
them engaged. The `resourceId` value would be the object ID
(`ISSUER_ID.OBJECT_SUFFIX`).

    # Update
    PUT https://walletobjects.googleapis.com/walletobjects/v1/loyaltyobject/{resourceId}

    # Patch
    PATCH https://walletobjects.googleapis.com/walletobjects/v1/loyaltyobject/{resourceId}

For more information, see the
[API reference](https://developers.google.com/wallet/retail/loyalty-cards/rest/v1/loyaltyobject).

### Java


To start your integration in Java, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/java).

```java
/**
 * Update an object.
 *
 * <p><strong>Warning:</strong> This replaces all existing object attributes!
 *
 * @param issuerId The issuer ID being used for this request.
 * @param objectSuffix Developer-defined unique ID for this pass object.
 * @return The pass object ID: "{issuerId}.{objectSuffix}"
 */
public String updateObject(String issuerId, String objectSuffix) throws IOException {
  LoyaltyObject updatedObject;

  // Check if the object exists
  try {
    updatedObject =
        service.loyaltyobject().get(String.format("%s.%s", issuerId, objectSuffix)).execute();
  } catch (GoogleJsonResponseException ex) {
    if (ex.getStatusCode() == 404) {
      // Object does not exist
      System.out.printf("Object %s.%s not found!%n", issuerId, objectSuffix);
      return String.format("%s.%s", issuerId, objectSuffix);
    } else {
      // Something else went wrong...
      ex.printStackTrace();
      return String.format("%s.%s", issuerId, objectSuffix);
    }
  }

  // Object exists
  // Update the object by adding a link
  Uri newLink =
      new Uri()
          .setUri("https://developers.google.com/wallet")
          .setDescription("New link description");

  if (updatedObject.getLinksModuleData() == null) {
    // LinksModuleData was not set on the original object
    updatedObject.setLinksModuleData(new LinksModuleData().setUris(List.of(newLink)));
  } else {
    updatedObject.getLinksModuleData().getUris().add(newLink);
  }

  LoyaltyObject response =
      service
          .loyaltyobject()
          .update(String.format("%s.%s", issuerId, objectSuffix), updatedObject)
          .execute();

  System.out.println("Object update response");
  System.out.println(response.toPrettyString());

  return response.getId();
}
```

### PHP


To start your integration in PHP, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/php).

```php
/**
 * Update an object.
 *
 * **Warning:** This replaces all existing object attributes!
 *
 * @param string $issuerId The issuer ID being used for this request.
 * @param string $objectSuffix Developer-defined unique ID for this pass object.
 *
 * @return string The pass object ID: "{$issuerId}.{$objectSuffix}"
 */
public function updateObject(string $issuerId, string $objectSuffix)
{
  // Check if the object exists
  try {
    $updatedObject = $this->service->loyaltyobject->get("{$issuerId}.{$objectSuffix}");
  } catch (Google\Service\Exception $ex) {
    if (!empty($ex->getErrors()) && $ex->getErrors()[0]['reason'] == 'resourceNotFound') {
      print("Object {$issuerId}.{$objectSuffix} not found!");
      return "{$issuerId}.{$objectSuffix}";
    } else {
      // Something else went wrong...
      print_r($ex);
      return "{$issuerId}.{$objectSuffix}";
    }
  }

  // Update the object by adding a link
  $newLink = new Uri([
    'uri' => 'https://developers.google.com/wallet',
    'description' => 'New link description'
  ]);

  $linksModuleData = $updatedObject->getLinksModuleData();
  if (is_null($linksModuleData)) {
    // LinksModuleData was not set on the original object
    $linksModuleData = new LinksModuleData([
      'uris' => []
    ]);
  }
  $uris = $linksModuleData->getUris();
  array_push(
    $uris,
    $newLink
  );
  $linksModuleData->setUris($uris);

  $updatedObject->setLinksModuleData($linksModuleData);

  $response = $this->service->loyaltyobject->update("{$issuerId}.{$objectSuffix}", $updatedObject);

  print "Object update response\n";
  print_r($response);

  return $response->id;
}
```

### Python


To start your integration in Python, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/python).

```python
def update_object(self, issuer_id: str, object_suffix: str) -> str:
    """Update an object.

    **Warning:** This replaces all existing object attributes!

    Args:
        issuer_id (str): The issuer ID being used for this request.
        object_suffix (str): Developer-defined unique ID for the pass object.

    Returns:
        The pass object ID: f"{issuer_id}.{object_suffix}"
    """

    # Check if the object exists
    try:
        response = self.client.loyaltyobject().get(resourceId=f'{issuer_id}.{object_suffix}').execute()
    except HttpError as e:
        if e.status_code == 404:
            print(f'Object {issuer_id}.{object_suffix} not found!')
            return f'{issuer_id}.{object_suffix}'
        else:
            # Something else went wrong...
            print(e.error_details)
            return f'{issuer_id}.{object_suffix}'

    # Object exists
    updated_object = response

    # Update the object by adding a link
    new_link = {
        'uri': 'https://developers.google.com/wallet',
        'description': 'New link description'
    }
    if not updated_object.get('linksModuleData'):
        updated_object['linksModuleData'] = {'uris': []}
    updated_object['linksModuleData']['uris'].append(new_link)

    response = self.client.loyaltyobject().update(
        resourceId=f'{issuer_id}.{object_suffix}',
        body=updated_object).execute()

    print('Object update response')
    print(response)

    return f'{issuer_id}.{object_suffix}'
```

### C#


To start your integration in C#, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/dotnet).

```c#
/// <summary>
/// Update an object.
/// <para />
/// <strong>Warning:</strong> This replaces all existing class attributes!
/// </summary>
/// <param name="issuerId">The issuer ID being used for this request.</param>
/// <param name="objectSuffix">Developer-defined unique ID for this pass object.</param>
/// <returns>The pass object ID: "{issuerId}.{objectSuffix}"</returns>
public string UpdateObject(string issuerId, string objectSuffix)
{
  // Check if the object exists
  Stream responseStream = service.Loyaltyobject
      .Get($"{issuerId}.{objectSuffix}")
      .ExecuteAsStream();

  StreamReader responseReader = new StreamReader(responseStream);
  JObject jsonResponse = JObject.Parse(responseReader.ReadToEnd());

  if (jsonResponse.ContainsKey("error"))
  {
    if (jsonResponse["error"].Value<int>("code") == 404)
    {
      // Object does not exist
      Console.WriteLine($"Object {issuerId}.{objectSuffix} not found!");
      return $"{issuerId}.{objectSuffix}";
    }
    else
    {
      // Something else went wrong...
      Console.WriteLine(jsonResponse.ToString());
      return $"{issuerId}.{objectSuffix}";
    }
  }

  // Object exists
  LoyaltyObject updatedObject = JsonConvert.DeserializeObject<LoyaltyObject>(jsonResponse.ToString());

  // Update the object by adding a link
  Google.Apis.Walletobjects.v1.Data.Uri newLink = new Google.Apis.Walletobjects.v1.Data.Uri
  {
    UriValue = "https://developers.google.com/wallet",
    Description = "New link description"
  };

  if (updatedObject.LinksModuleData == null)
  {
    // LinksModuleData was not set on the original object
    updatedObject.LinksModuleData = new LinksModuleData
    {
      Uris = new List<Google.Apis.Walletobjects.v1.Data.Uri>()
    };
  }
  updatedObject.LinksModuleData.Uris.Add(newLink);

  responseStream = service.Loyaltyobject
      .Update(updatedObject, $"{issuerId}.{objectSuffix}")
      .ExecuteAsStream();

  responseReader = new StreamReader(responseStream);
  jsonResponse = JObject.Parse(responseReader.ReadToEnd());

  Console.WriteLine("Object update response");
  Console.WriteLine(jsonResponse.ToString());

  return $"{issuerId}.{objectSuffix}";
}
```

### Node.js


To start your integration in Node, refer to our complete
[code samples on GitHub](https://github.com/google-wallet/rest-samples/tree/main/nodejs).

```javascript
/**
 * Update an object.
 *
 * **Warning:** This replaces all existing object attributes!
 *
 * @param {string} issuerId The issuer ID being used for this request.
 * @param {string} objectSuffix Developer-defined unique ID for the pass object.
 *
 * @returns {string} The pass object ID: `${issuerId}.${objectSuffix}`
 */
async updateObject(issuerId, objectSuffix) {
  let response;

  // Check if the object exists
  try {
    response = await this.client.loyaltyobject.get({
      resourceId: `${issuerId}.${objectSuffix}`
    });
  } catch (err) {
    if (err.response && err.response.status === 404) {
      console.log(`Object ${issuerId}.${objectSuffix} not found!`);
      return `${issuerId}.${objectSuffix}`;
    } else {
      // Something else went wrong...
      console.log(err);
      return `${issuerId}.${objectSuffix}`;
    }
  }

  // Object exists
  let updatedObject = response.data;

  // Update the object by adding a link
  let newLink = {
    'uri': 'https://developers.google.com/wallet',
    'description': 'New link description'
  }
  if (updatedObject['linksModuleData'] === undefined) {
    updatedObject['linksModuleData'] = {
      'uris': [newLink]
    };
  } else {
    updatedObject['linksModuleData']['uris'].push(newLink);
  }

  response = await this.client.loyaltyobject.update({
    resourceId: `${issuerId}.${objectSuffix}`,
    requestBody: updatedObject
  });

  console.log('Object update response');
  console.log(response);

  return `${issuerId}.${objectSuffix}`;
}
```
