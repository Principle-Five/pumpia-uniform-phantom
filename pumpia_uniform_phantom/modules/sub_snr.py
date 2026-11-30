"""
Subtraction SNR module for uniform phantom
"""
import math
import numpy as np
import matplotlib.pyplot as plt

from pumpia.module_handling.modules import PhantomModule
from pumpia.module_handling.fields.roi_fields import GeneralROIField
from pumpia.module_handling.fields.viewer_fields import MonochromeDicomViewerField
from pumpia.widgets.viewers import MonochromeDicomViewer
from pumpia.module_handling.fields.simple import (PercField,
                                                  FloatField,
                                                  BoolField,
                                                  StringField)
from pumpia.image_handling.roi_structures import EllipseROI, RectangleROI
from pumpia.file_handling.dicom_structures import Series, Instance
from pumpia.file_handling.dicom_tags import MRTags
from pumpia.module_handling.context import PhantomContext
from pumpia.widgets.context_managers import AutoPhantomManager


class SubSNR(PhantomModule):
    """
    Module for subtraction method SNR on uniform phantom.
    """
    context_manager = AutoPhantomManager()
    show_draw_rois_button = True
    show_analyse_button = True
    title = "Subtraction SNR"

    viewer1 = MonochromeDicomViewerField(row=0, column=0)
    viewer2 = MonochromeDicomViewerField(row=0, column=1, allow_changing_rois=False)

    series_name1 = StringField(read_only=True)
    series_name2 = StringField(read_only=True)

    size = PercField(70, verbose_name="Size (%)")
    bw_cor_bool = BoolField(verbose_name="Bandwidth Correction")
    ref_bandwidth = FloatField(1, verbose_name="Reference Bandwidth (Hz/px)")
    pe_cor_bool = BoolField(verbose_name="Phase Encode Correction")
    ref_pe_steps = FloatField(1, verbose_name="Reference Number of Phase Encode Steps")
    thickness_bool = BoolField(verbose_name="Slice Thickness Correction")
    ref_thickness = FloatField(1, verbose_name="Reference Slice Thickness (mm)")
    pix_size_bool = BoolField(verbose_name="Pixel Size Correction")
    ref_pix_size = FloatField(1, verbose_name="Reference Pixel Size (mm)")
    avg_cor_bool = BoolField(verbose_name="Averages Correction")
    ref_avg = FloatField(1, verbose_name="Reference Number of Averages")

    bw_cor = FloatField(verbose_name="Bandwidth Correction",
                       reset_on_analysis=True,
                       read_only=True)
    pixel_size_cor = FloatField(verbose_name="Pixel Size Correction",
                                reset_on_analysis=True,
                                read_only=True)
    thickness_cor = FloatField(verbose_name="Slice Thickness Correction",
                               reset_on_analysis=True,
                               read_only=True)
    pe_cor = FloatField(verbose_name="Phase Encode Correction",
                        reset_on_analysis=True,
                        read_only=True)
    avg_cor = FloatField(verbose_name="Averages Correction",
                         reset_on_analysis=True,
                         read_only=True)
    signal = FloatField(reset_on_analysis=True,
                        read_only=True)
    noise = FloatField(reset_on_analysis=True,
                       read_only=True)
    snr = FloatField(verbose_name="SNR",
                     reset_on_analysis=True,
                     read_only=True)
    cor_snr = FloatField(verbose_name="Corrected SNR",
                         reset_on_analysis=True,
                         read_only=True)
    user_cor_snr = FloatField(verbose_name="User Corrected SNR",
                              reset_on_analysis=True,
                              read_only=True)

    signal_roi1 = GeneralROIField("SNR ROI1", default_type="ROI rectangle")
    signal_roi2 = GeneralROIField("SNR ROI2", allow_manual_draw=False)

    def on_image_load(self, viewer: MonochromeDicomViewer) -> None:
        super().on_image_load(viewer)
        if viewer.image is not None:
            if isinstance(viewer.image, Instance):
                image = viewer.image.series
            else:
                image = viewer.image
            if viewer is self.viewer1:
                self.series_name1 = f"{image}"
            elif viewer is self.viewer2:
                self.series_name2 = f"{image}"

    def draw_rois(self, context: PhantomContext, batch: bool = False) -> None:
        if isinstance(self.viewer1.image, (Instance, Series)):
            factor = self.size / 100
            if context.shape == "rectangle":
                xmin = round(context.xcent - (factor * context.x_length / 2))
                xmax = round(context.xcent + (factor * context.x_length / 2))
                ymin = round(context.ycent - (factor * context.y_length / 2))
                ymax = round(context.ycent + (factor * context.y_length / 2))
                self.signal_roi1.register_roi(RectangleROI(self.viewer1.image,
                                                           xmin,
                                                           ymin,
                                                           xmax - xmin,
                                                           ymax - ymin,
                                                           slice_num=self.viewer1.current_slice))
            else:
                a = round(factor * context.x_length / 2)
                b = round(factor * context.y_length / 2)
                self.signal_roi1.register_roi(EllipseROI(self.viewer1.image,
                                                         round(context.xcent),
                                                         round(context.ycent),
                                                         a,
                                                         b,
                                                         slice_num=self.viewer1.current_slice))

    def post_roi_register(self, roi_input: GeneralROIField):
        if (roi_input == self.signal_roi1
                and self.signal_roi1.roi is not None):
            if self.manager is not None:
                self.manager.add_roi(self.signal_roi1.roi)

            if isinstance(self.viewer2.image, (Instance, Series)):
                image = self.viewer2.image
                roi = self.signal_roi1.roi.copy_to_image(image,
                                                         image.current_slice,
                                                         "SNR ROI",
                                                         True)
                self.signal_roi2.register_roi(roi)
                if (self.signal_roi2.roi is not None
                        and self.manager is not None):
                    self.manager.add_roi(self.signal_roi2.roi)

    def link_rois_viewers(self):
        self.signal_roi1.viewer = self.viewer1
        self.signal_roi2.viewer = self.viewer2

    def analyse(self, batch: bool = False):
        if self.signal_roi1.roi is not None and self.signal_roi2.roi is not None:
            roi1 = self.signal_roi1.roi
            roi2 = self.signal_roi2.roi
            roi_sum = roi1.pixel_values + roi2.pixel_values
            roi_sub = np.array(roi1.pixel_values) - np.array(roi2.pixel_values)
            sum_roi = np.mean(roi_sum)
            if isinstance(sum_roi, float):
                self.signal = sum_roi
            roi_noise = np.std(roi_sub) / math.sqrt(2)
            if isinstance(roi_noise, float):
                self.noise = roi_noise
            snr = sum_roi / roi_noise
            if isinstance(snr, float):
                self.snr = snr

            cor_snr = snr
            user_snr = snr

            image = roi1.image
            if isinstance(image, Instance):
                px_cor = 1
                thk_cor = 1
                bw_cor = 1
                avg_cor = 1
                pe_cor = 1

                if image.slice_thickness is not None:
                    self.logger.info("slice thickness = %s", image.slice_thickness)
                    thk_cor = 1 / image.slice_thickness
                    self.thickness_cor = thk_cor

                if image.pixel_spacing is not None:
                    self.logger.info("pixel spacing= %s", image.pixel_spacing)
                    px_cor = 1 / math.prod(image.pixel_spacing)
                    self.pixel_size_cor = px_cor

                try:
                    im_bw = image.get_value(MRTags.PixelBandwidth, True)
                    self.logger.info("image bandwidth = %s", im_bw)
                    try:
                        im_bw = float(im_bw)
                    except (ValueError, TypeError):
                        self.logger.error("image bandwidth not convertable to float")
                        im_bw = 1
                except KeyError:
                    self.logger.warning("image bandwidth not found")
                    im_bw = 1
                bw_cor = math.sqrt(im_bw)
                self.bw_cor = bw_cor

                try:
                    im_av = image.get_value(MRTags.NumberOfAverages, True)
                    self.logger.info("image averages = %s", im_av)
                    try:
                        im_av = float(im_av)
                    except (ValueError, TypeError):
                        im_av = 1
                except KeyError:
                    im_av = 1
                    self.logger.warning("image averages not found")
                avg_cor = 1 / math.sqrt(im_av)
                self.avg_cor = avg_cor

                try:
                    im_pe = float(
                        image.get_value(MRTags.NumberOfPhaseEncodingSteps, True))
                    self.logger.info("phase encode steps from No. PE Steps tag.")
                except (KeyError, ValueError, TypeError):
                    try:
                        percent_sampling = float(
                            image.get_value(MRTags.PercentSampling, True)) / 100
                        try:
                            num = int(max(image.get_value(MRTags.AcquisitionMatrix, True)[2:]))
                            im_pe = percent_sampling * num
                            self.logger.info("phase encode steps from acquisition matrix tag.")
                        except (KeyError, ValueError, TypeError):
                            if image.get_value(
                                    MRTags.InPlanePhaseEncodingDirection, True) == "ROW":
                                num = int(image.get_value(MRTags.Rows, True))
                            else:
                                num = int(image.get_value(MRTags.Columns, True))
                            im_pe = percent_sampling * num
                            self.logger.info("phase encode steps from rows/columns tag.")
                    except (KeyError, ValueError, TypeError):
                        im_pe = 1
                        self.logger.warning("phase encode steps not found in DICOM tags.")

                self.logger.info("phase encode steps = %s", im_pe)
                pe_cor = 1 / math.sqrt(im_pe)
                self.pe_cor = pe_cor

                cor_snr = snr * thk_cor * px_cor * bw_cor * avg_cor * pe_cor

                if self.thickness_bool:
                    user_snr = user_snr * thk_cor*self.ref_thickness

                if self.pix_size_bool:
                    user_snr = user_snr * px_cor*(self.ref_pix_size**2)

                if self.bw_cor_bool:
                    user_snr = user_snr * bw_cor / math.sqrt(self.ref_bandwidth)

                if self.avg_cor_bool:
                    user_snr = user_snr * avg_cor*math.sqrt(self.ref_avg)

                if self.pe_cor_bool:
                    user_snr = user_snr * pe_cor * math.sqrt(self.ref_pe_steps)

            self.cor_snr = cor_snr
            self.user_cor_snr = user_snr

    def load_commands(self):
        self.register_command("Show Subtraction Image", self.show_sub_image)

    def show_sub_image(self):
        if self.signal_roi1.roi is not None and self.signal_roi2.roi is not None:
            roi1 = self.signal_roi1.roi
            roi2 = self.signal_roi2.roi
            sub_array = roi1.image.array[0] - roi2.image.array[0]
            plt.imshow(sub_array, cmap='grey')
            plt.colorbar()
            plt.show()
